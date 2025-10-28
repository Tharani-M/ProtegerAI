from pydantic import BaseModel
from datetime import date
from typing import Optional

class AssetCreate(BaseModel):
    name: str
    category: str
    purchase_date: date
    serial_number: str

class AssetUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    purchase_date: Optional[date] = None
    serial_number: Optional[str] = None

class AssetResponse(BaseModel):
    id: int
    name: str
    category: str
    purchase_date: date
    serial_number: str
    
    class Config:
        from_attributes = True