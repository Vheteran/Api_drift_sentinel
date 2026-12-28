from typing import Optional

from pydantic import BaseModel, HttpUrl


class EndpointRegister(BaseModel):
    name: str
    url: HttpUrl
    method: str = "GET"
    headers: Optional[dict] = None
    auth_credential: Optional[str] = None


class EndpointRead(BaseModel):
    id: str
    name: str
    url: str
    method: str
    is_active: bool
    has_credential: bool
