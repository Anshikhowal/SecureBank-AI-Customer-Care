from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "SecureBank AI Customer Care"
    database_path: str = "securebank.db"
    ai_mode: str = "live"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    exotel_enabled: bool = False
    exotel_account_sid: str = ""
    exotel_api_key: str = ""
    exotel_api_token: str = ""
    exotel_base_url: str = "https://api.in.exotel.com"
    exotel_caller_id: str = ""
    public_base_url: str = ""
    max_concurrent_calls: int = 5
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    sarvam_api_key: str = ""
    sarvam_stt_model: str = "saaras:v4"
    sarvam_tts_model: str = "bulbul:v4-flash"
    sarvam_tts_speaker: str = "anushka"

settings = Settings()
