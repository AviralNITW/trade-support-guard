"""FastAPI API: Supabase Postgres + pgvector and Google Gemini, durable conversation, isolated memory."""
import hmac, time, uuid, json, logging, threading
from collections import deque
from pathlib import Path
import rius
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from app.config import settings
from app.db import init, connect, message, event, policies, history, save_fact, facts
from app.services.guardrails import validate
from app.services.facts import extract_facts
from app.services.memory import seed_policies, upsert_fact
from app.agents.workflow import build


BASE = Path(__file__).parent
app = FastAPI(title='Enterprise Multi-Agent Support')
app.mount('/static', StaticFiles(directory=BASE/'static'), name='static')
templates = Jinja2Templates(directory=BASE/'templates')
workflow = None
_checkpoint_context = None


# --- Basic abuse protection (per warm instance, best effort) ---
_hits: dict[str, deque] = {}
_hits_lock = threading.Lock()


def _rate_limited(ip: str) -> bool:
    limit = settings.rate_limit_per_minute
    if limit <= 0:
        return False
    now = time.time()
    with _hits_lock:
        if len(_hits) > 5000:
            for key in [k for k, v in _hits.items() if not v or now - v[-1] > 60]:
                _hits.pop(key, None)
        q = _hits.setdefault(ip, deque())
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            return True
        q.append(now)
    return False


def require_admin(x_admin_key: str | None = Header(default=None),
                  authorization: str | None = Header(default=None)):
    """Admin endpoints stay closed until ADMIN_API_KEY is set."""
    expected = settings.admin_api_key
    if not expected:
        raise HTTPException(503, 'Admin endpoints are disabled: set ADMIN_API_KEY to enable.')
    supplied = x_admin_key or ''
    if not supplied and authorization and authorization.lower().startswith('bearer '):
        supplied = authorization[7:].strip()
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(401, 'Invalid or missing admin key.')


@app.middleware('http')
async def security_middleware(request: Request, call_next):
    if request.method == 'POST' and request.url.path in ('/api/chat', '/api/approve'):
        ip = (request.headers.get('x-forwarded-for') or '').split(',')[0].strip() or (request.client.host if request.client else 'unknown')
        if _rate_limited(ip):
            from fastapi.responses import JSONResponse
            return JSONResponse({'detail': 'Too many requests. Please wait a minute.'}, status_code=429)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
    response.headers['Content-Security-Policy'] = (
        "default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
        "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    )
    return response



@app.on_event('startup')
def startup():
    global workflow, _checkpoint_context
    if not settings.database_url: raise RuntimeError('DATABASE_URL is required')
    init()
    if settings.rius_api_key:
        rius.init(api_key=settings.rius_api_key, service_name=settings.rius_service_name,
                  capture_content=settings.rius_capture_content)
    _checkpoint_context = PostgresSaver.from_conn_string(settings.database_url)
    checkpointer = _checkpoint_context.__enter__()
    checkpointer.setup()
    workflow = build(checkpointer)
    try:
        result = seed_policies(policies())
        event('system', 'knowledge_seeded', result)
    except Exception:
        # Do not take the whole site down if Gemini embedding fails; the app keeps serving.
        logging.getLogger(__name__).exception('Policy seeding failed')



@app.on_event('shutdown')
def shutdown():
    if _checkpoint_context is not None: _checkpoint_context.__exit__(None,None,None)

class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = None

class ApprovalRequest(BaseModel):
    thread_id: str
    approved: bool

def view(thread_id):
    state = workflow.get_state({'configurable': {'thread_id': thread_id}})
    if state.interrupts:
        return {'thread_id':thread_id,'status':'approval_required','approval':state.interrupts[0].value}
    return {'thread_id':thread_id,'status':'completed',
            'answer':state.values.get('answer','No response available.')}

@app.get('/')
def home(request: Request): return templates.TemplateResponse(request, 'index.html', {})

@app.post('/api/chat')
@rius.observe
def chat(req: ChatRequest):
    thread = req.thread_id or str(uuid.uuid4())
    if req.thread_id:
        old = workflow.get_state({'configurable': {'thread_id': thread}})
        if old.interrupts:
            raise HTTPException(409,'Resolve pending human approval before sending another message.')
    try:
        validate(req.question)
    except ValueError as e:
        event(thread,'guardrail_blocked',{'reason':str(e)})
        return {'thread_id':thread,'status':'completed','answer':'I cannot help with that request.'}
    try:
        # Explicit facts are persisted in Postgres and pgvector. Do not swallow vector errors.
        extracted = extract_facts(req.question)
        for key,value in extracted.items():
            upsert_fact(thread,key,value)
            save_fact(thread,key,value)
        message(thread,'user',req.question)
        workflow.invoke({'question':req.question,'thread_id':thread},
                        config={'configurable':{'thread_id':thread}})
        result = view(thread)
        if result['status']=='completed': message(thread,'assistant',result['answer'])
        return result
    except Exception as e:
        logging.getLogger(__name__).exception('Chat workflow failed')
        event(thread,'error',{'error_type':type(e).__name__,'message':str(e)[:300]})
        detail = (f'Workflow failed ({type(e).__name__}): {str(e)[:240]}'
                  if settings.debug_errors else 'Workflow failed. Please try again.')
        raise HTTPException(500, detail)


@app.post('/api/approve')
@rius.observe
def approve(req: ApprovalRequest):
    state = workflow.get_state({'configurable':{'thread_id':req.thread_id}})
    if not state.interrupts: raise HTTPException(409,'No pending approval for this case')
    try:
        workflow.invoke(Command(resume={'approved':req.approved}),
                        config={'configurable':{'thread_id':req.thread_id}})
    except Exception:
        logging.getLogger(__name__).exception('Approval workflow failed')
        raise HTTPException(500,'Approval failed; inspect server logs.')
    result = view(req.thread_id)
    if result['status']=='completed': message(req.thread_id,'assistant',result['answer'])
    return result


@app.get('/api/events/{thread_id}')
def events(thread_id: str):
    with connect() as c:
        rows=c.execute('SELECT kind,detail,created_at FROM events WHERE thread_id=%s ORDER BY created_at',(thread_id,)).fetchall()
    return [{'kind':r['kind'],'detail':r['detail'],'created_at':r['created_at'].isoformat()} for r in rows]

@app.get('/api/health')
def health():
    return {'ok':workflow is not None,'vector_store':'supabase-pgvector','semantic_memory_namespace':'customer-memory'}

@app.get('/api/knowledge')
def knowledge():
    return {'documents':[{'id':d['id'],'title':d['title']} for d in policies()], 'source':'supabase-pgvector'}

@app.get('/api/orders', dependencies=[Depends(require_admin)])
def orders():
    # Local teaching dashboard only: protect this endpoint before internet deployment.
    with connect() as c:
        rows=c.execute('SELECT id,status,amount,refunded FROM orders ORDER BY id').fetchall()
    return {'orders':[dict(r,amount=float(r['amount'])) for r in rows]}

@app.get('/api/history/{thread_id}')
def conversation_history(thread_id: str): return history(thread_id)

@app.get('/api/memory/{thread_id}', dependencies=[Depends(require_admin)])
def memory_info(thread_id: str):
    # Never expose this unauthenticated in public deployments.
    return {'thread_id':thread_id,'facts':facts(thread_id),
            'namespace':'customer-memory','vector_store':'supabase-pgvector'}

@app.get('/api/refund-requests/{thread_id}', dependencies=[Depends(require_admin)])
def refund_requests(thread_id: str):
    # Development-only: do not expose this endpoint without authentication.
    with connect() as c:
        rows=c.execute('SELECT id,order_id,decision,amount,created_at,decided_at FROM refund_requests WHERE thread_id=%s ORDER BY created_at DESC',(thread_id,)).fetchall()
    return [{'id':str(r['id']),'order_id':r['order_id'],'decision':r['decision'],'amount':float(r['amount']),'created_at':r['created_at'].isoformat(),'decided_at':r['decided_at'].isoformat() if r['decided_at'] else None} for r in rows]
