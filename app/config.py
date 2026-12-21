from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    gemini_api_key: str = ''
    gemini_chat_model: str = Field(
        default='gemini-3.5-flash-lite',
        validation_alias=AliasChoices('GEMINI_CHAT_MODEL', 'GEMINI_MODEL'),
    )
    gemini_embed_model: str = 'gemini-embedding-001'
    database_url: str = ''
    rius_api_key: str = ''
    rius_service_name: str = 'enterprise-multi-agent'
    rius_capture_content: bool = False
    enable_nemo: bool = False
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')

    
settings=Settings()
