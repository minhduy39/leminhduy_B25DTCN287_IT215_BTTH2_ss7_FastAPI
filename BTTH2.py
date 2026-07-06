from fastapi import FastAPI, status, Request, HTTPException
from datetime import datetime
from pydantic import BaseModel
from typing import Optional, Any
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.responses import JSONResponse
import re


class StandardResponse(BaseModel):
    status_code: int
    message: str
    data: Optional[Any] = None
    errors: Optional[str] = None
    timestamp: str
    path: str


def build_response(status_code: int, message: str, path: str, data: Optional[Any] = None, errors: Optional[str] = None):
    return {
        "status_code": status_code,
        "message": message,
        "data": data,
        "errors": errors,
        "timestamp": datetime.now().isoformat(),
        "path": path,
    }


def success_response(data: Any = None, message: str = "Success", status_code: int = status.HTTP_200_OK, path: str = ""):
    return JSONResponse(status_code=status_code, content=build_response(status_code, message, path, data, None))


def error_response(errors: str, message: str = "Request failed", status_code: int = status.HTTP_400_BAD_REQUEST, path: str = ""):
    return JSONResponse(status_code=status_code, content=build_response(status_code, message, path, None, errors))


app = FastAPI()


@app.exception_handler(HTTPException)
def http_exception_handler(request: Request, exc: HTTPException):
    return error_response(
        errors=str(exc.detail),
        message="Request failed",
        status_code=exc.status_code,
        path=request.url.path,
    )


@app.exception_handler(RequestValidationError)
def validation_exception_handler(request: Request, exc: RequestValidationError):
    return error_response(
        errors=str(exc.errors()),
        message="Validation error",
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        path=request.url.path,
    )


@app.exception_handler(Exception)
def generic_exception_handler(request: Request, exc: Exception):
    return error_response(
        errors=str(exc),
        message="Internal server error",
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        path=request.url.path,
    )


ASSET_STATUSES = ["READY", "ALLOCATED", "REPAIRING", "SCRAPPED"]
EMAIL_PATTERN = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"

assets = [
    {"id": 1, "serial_number": "SN-MAC-01", "model": "MacBook Pro M3", "stock_available": 5, "status": "READY"},
    {"id": 2, "serial_number": "SN-DELL-02", "model": "Dell UltraSharp 27", "stock_available": 10, "status": "READY"},
    {"id": 3, "serial_number": "SN-THINK-03", "model": "ThinkPad X1 Carbon", "stock_available": 0, "status": "REPAIRING"},
]

allocations = [
    {
        "id": 1,
        "asset_id": 1,
        "employee_email": "dev.nguyen@company.com",
        "allocated_quantity": 1,
        "start_date": "2026-07-01",
        "duration_months": 12,
    }
]


class AssetCreate(BaseModel):
    serial_number: str
    model: str
    stock_available: int
    status: str


class AssetUpdate(BaseModel):
    serial_number: Optional[str] = None
    model: Optional[str] = None
    stock_available: Optional[int] = None
    status: Optional[str] = None


class AllocationCreate(BaseModel):
    asset_id: int
    employee_email: str
    allocated_quantity: int
    start_date: str
    duration_months: int


def find_asset(asset_id: int):
    return next((a for a in assets if a["id"] == asset_id), None)


def next_asset_id():
    return max((a["id"] for a in assets), default=0) + 1


def next_allocation_id():
    return max((a["id"] for a in allocations), default=0) + 1


@app.post("/assets")
def create_asset(payload: AssetCreate, request: Request):
    if any(a["serial_number"] == payload.serial_number for a in assets):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Serial number already exists")

    if len(payload.model) < 2 or len(payload.model) > 255:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Model length must be between 2 and 255 characters")

    if payload.stock_available < 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Stock available must be greater than or equal to 0")

    if payload.status not in ASSET_STATUSES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid status value")

    new_asset = {
        "id": next_asset_id(),
        "serial_number": payload.serial_number,
        "model": payload.model,
        "stock_available": payload.stock_available,
        "status": payload.status,
    }
    assets.append(new_asset)
    return success_response(data=new_asset, message="Asset created", status_code=status.HTTP_201_CREATED, path=request.url.path)


@app.get("/assets")
def get_assets(request: Request, keyword: Optional[str] = None, status_filter: Optional[str] = None, min_stock: Optional[int] = None):
    result = assets

    if keyword:
        keyword_lower = keyword.lower()
        result = [a for a in result if keyword_lower in a["serial_number"].lower() or keyword_lower in a["model"].lower()]

    if status_filter:
        result = [a for a in result if a["status"] == status_filter]

    if min_stock is not None:
        result = [a for a in result if a["stock_available"] >= min_stock]

    return success_response(data=result, path=request.url.path)


@app.get("/assets/{asset_id}")
def get_asset(asset_id: int, request: Request):
    asset = find_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    return success_response(data=asset, path=request.url.path)


@app.put("/assets/{asset_id}")
def update_asset(asset_id: int, payload: AssetUpdate, request: Request):
    asset = find_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")

    if payload.serial_number is not None:
        if any(a["serial_number"] == payload.serial_number and a["id"] != asset_id for a in assets):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Serial number already exists")
        asset["serial_number"] = payload.serial_number

    if payload.model is not None:
        if len(payload.model) < 2 or len(payload.model) > 255:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Model length must be between 2 and 255 characters")
        asset["model"] = payload.model

    if payload.stock_available is not None:
        if payload.stock_available < 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Stock available must be greater than or equal to 0")
        asset["stock_available"] = payload.stock_available

    if payload.status is not None:
        if payload.status not in ASSET_STATUSES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid status value")
        asset["status"] = payload.status

    return success_response(data=asset, message="Asset updated", path=request.url.path)


@app.delete("/assets/{asset_id}")
def delete_asset(asset_id: int, request: Request):
    asset = find_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    assets.remove(asset)
    return success_response(data=None, message="Asset deleted", path=request.url.path)


@app.post("/allocations")
def create_allocation(payload: AllocationCreate, request: Request):
    asset = find_asset(payload.asset_id)
    if not asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")

    if asset["status"] != "READY":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Asset is not ready for allocation")

    if payload.allocated_quantity <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Allocated quantity must be greater than 0")

    if payload.allocated_quantity > asset["stock_available"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Allocated quantity exceeds available stock")

    if not re.match(EMAIL_PATTERN, payload.employee_email):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid employee email format")

    if payload.duration_months < 1 or payload.duration_months > 12:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Duration months must be between 1 and 12")

    new_allocation = {
        "id": next_allocation_id(),
        "asset_id": payload.asset_id,
        "employee_email": payload.employee_email,
        "allocated_quantity": payload.allocated_quantity,
        "start_date": payload.start_date,
        "duration_months": payload.duration_months,
    }
    allocations.append(new_allocation)
    return success_response(data=new_allocation, message="Allocation created", status_code=status.HTTP_201_CREATED, path=request.url.path)


@app.get("/allocations")
def get_allocations(request: Request):
    return success_response(data=allocations, path=request.url.path)