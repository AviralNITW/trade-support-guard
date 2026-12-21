from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_CHAT_MODEL = 'gemini-3.5-flash-lite'
DEFAULT_EMBED_MODEL = 'gemini-embedding-001'


class Settings(BaseSettings):
    gemini_api_key: str = ''
    gemini_chat_model: str = Field(
        default=DEFAULT_CHAT_MODEL,
        validation_alias=AliasChoices('GEMINI_CHAT_MODEL', 'GEMINI_MODEL'),
    )
    gemini_embed_model: str = DEFAULT_EMBED_MODEL
    database_url: str = ''
    admin_api_key: str = ''
    rate_limit_per_minute: int = 20
    debug_errors: bool = False
    rius_api_key: str = ''
    rius_service_name: str = 'enterprise-multi-agent'
    rius_capture_content: bool = False
    enable_nemo: bool = False
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')

    @field_validator('gemini_api_key', 'database_url', 'admin_api_key', mode='before')
    @classmethod
    def _strip_text(cls, value):
        return value.strip().strip('"\'') if isinstance(value, str) else value

    @field_validator('gemini_chat_model', mode='before')
    @classmethod
    def _clean_chat_model(cls, value):
        name = value.strip().strip('"\'').removeprefix('models/') if isinstance(value, str) else ''
        return name or DEFAULT_CHAT_MODEL

    @field_validator('gemini_embed_model', mode='before')
    @classmethod
    def _clean_embed_model(cls, value):
        name = value.strip().strip('"\'').removeprefix('models/') if isinstance(value, str) else ''
        return name or DEFAULT_EMBED_MODEL


settings=Settings()
