from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    DATABASE_URL: str = "postgresql+asyncpg://mappulse:mappulse_dev_pwd@localhost:5432/mappulse"
    AMAP_WEB_KEY: str = ""
    AMAP_SECURITY_CODE: str = ""
    CORS_ORIGINS: str = "*"
    # 阿里云短信（四项全填走真实下发，缺任一自动走演示模式：固定验证码界面直接显示）
    ALIYUN_SMS_ACCESS_KEY_ID: str = ""
    ALIYUN_SMS_ACCESS_KEY_SECRET: str = ""
    ALIYUN_SMS_SIGN_NAME: str = ""
    ALIYUN_SMS_TEMPLATE_CODE: str = ""
    ALIYUN_SMS_REGION_ID: str = "cn-hangzhou"
    SMS_DEMO_CODE: str = "123456"  # 演示模式固定验证码
    FORCE_DEMO_CODE: bool = False  # 测试服强制假验证码：即使配了短信凭证也用固定码，界面常驻提示

    # 频道自动分裂：以发言位置为中心 radius 公里内在线人数 >= min 时自动派生新频道
    CHANNEL_SPLIT_RADIUS_KM: float = 5.0
    CHANNEL_SPLIT_MIN: int = 10

    @property
    def cors_origins_list(self) -> List[str]:
        if self.CORS_ORIGINS.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
