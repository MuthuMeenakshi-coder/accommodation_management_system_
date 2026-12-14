import io
from datetime import date, datetime
from typing import Any

import openpyxl
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.core.security import hash_password
from app.database.session import get_db
from app.models.employee import Employee
from app.models.enums import EmploymentStatus, Gender, UserRole
from app.models.user import User
from app.schemas.user import validate_password_strength


router = APIRouter(prefix="/import", tags=["Bulk Excel Import"])

TEMPLATE_HEADERS = [
    "employee_code",
    "first_name",
    "last_name",
    "email",
    "phone_number",
    "department",
    "nationality",
    "gender",
    "contract_start_date",
    "contract_end_date",
    "create_resident_login",
    "password",
]


def _parse_date(value: Any, field_name: str, *, required: bool = False) -> date | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ValueError(f"{field_name} is required.")
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a valid YYYY-MM-DD date.") from exc


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in ("true", "yes", "1", "y")


@router.get("/residents/template")
def download_residents_excel_template(
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    """Download a sample Excel (.xlsx) template for bulk resident/employee import."""

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Residents"
    ws.append(TEMPLATE_HEADERS)
    ws.append([
        "EMP-1001",
        "Asha",
        "Rao",
        "asha.rao@company.com",
        "+919876543210",
        "Engineering",
        "Indian",
        "female",
        date.today().isoformat(),
        "",
        "false",
        "",
    ])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="residents_import_template.xlsx"'
        },
    )


@router.post("/residents")
async def bulk_import_residents_excel(
    file: UploadFile = File(...),
    dry_run: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    """Bulk import employee profiles (and optional resident user logins) from an Excel (.xlsx) workbook."""

    filename = (file.filename or "").lower()
    if not filename.endswith(".xlsx"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "UNSUPPORTED_FILE_FORMAT",
                "message": "Only .xlsx Excel workbooks are supported.",
            },
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "EMPTY_FILE", "message": "Uploaded file is empty."},
        )

    try:
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_EXCEL_FILE", "message": "Unable to parse the Excel workbook."},
        ) from exc

    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if len(rows) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "NO_DATA_ROWS", "message": "The workbook must include a header row and at least one data row."},
        )

    headers = [str(cell).strip().lower() if cell is not None else "" for cell in rows[0]]
    required_columns = {"employee_code", "first_name", "email", "department", "nationality", "gender", "contract_start_date"}
    missing_columns = sorted(required_columns - set(headers))
    if missing_columns:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "MISSING_REQUIRED_COLUMNS",
                "message": f"Missing required column(s): {', '.join(missing_columns)}",
            },
        )

    col_index = {name: idx for idx, name in enumerate(headers) if name}

    created_records: list[dict] = []
    errors: list[dict] = []
    seen_codes: set[str] = set()
    seen_emails: set[str] = set()

    for row_num, row_values in enumerate(rows[1:], start=2):
        if all(v is None or str(v).strip() == "" for v in row_values):
            continue

        def cell(col: str) -> Any:
            idx = col_index.get(col)
            return row_values[idx] if idx is not None and idx < len(row_values) else None

        try:
            code = str(cell("employee_code") or "").strip()
            first_name = str(cell("first_name") or "").strip()
            last_name = str(cell("last_name") or "").strip() or None
            email = str(cell("email") or "").strip().lower()
            phone_number = str(cell("phone_number") or "").strip() or None
            department = str(cell("department") or "").strip()
            nationality = str(cell("nationality") or "").strip()
            gender_raw = str(cell("gender") or "").strip().lower()

            if len(code) < 2:
                raise ValueError("employee_code must be at least 2 characters.")
            if not first_name:
                raise ValueError("first_name is required.")
            if "@" not in email or "." not in email.split("@")[-1]:
                raise ValueError("A valid email is required.")
            if len(department) < 2 or len(nationality) < 2:
                raise ValueError("department and nationality must be at least 2 characters.")

            try:
                gender = Gender(gender_raw)
            except ValueError as exc:
                raise ValueError("gender must be male, female, other, or prefer_not_to_say.") from exc

            contract_start = _parse_date(cell("contract_start_date"), "contract_start_date", required=True)
            contract_end = _parse_date(cell("contract_end_date"), "contract_end_date", required=False)
            if contract_end is not None and contract_start is not None and contract_end < contract_start:
                raise ValueError("contract_end_date cannot be before contract_start_date.")

            if code.lower() in seen_codes or email in seen_emails:
                raise ValueError("Duplicate employee_code or email within the uploaded file.")

            existing_emp = db.scalar(
                select(Employee.id).where(
                    or_(
                        func.lower(Employee.employee_code) == code.lower(),
                        func.lower(Employee.email) == email,
                    )
                )
            )
            if existing_emp is not None:
                raise ValueError("An employee with this code or email already exists in the database.")

            create_login = _parse_bool(cell("create_resident_login"))
            raw_password = str(cell("password") or "")
            if create_login:
                if len(raw_password) < 12 or len(raw_password) > 128:
                    raise ValueError("password must be 12-128 characters when create_resident_login is true.")
                validate_password_strength(raw_password)
                existing_user = db.scalar(
                    select(User.id).where(func.lower(User.email) == email)
                )
                if existing_user is not None:
                    raise ValueError("A user account with this email already exists.")

            seen_codes.add(code.lower())
            seen_emails.add(email)

            user_id = None
            if not dry_run:
                if create_login:
                    user = User(
                        email=email,
                        full_name=f"{first_name} {last_name or ''}".strip(),
                        password_hash=hash_password(raw_password),
                        role=UserRole.RESIDENT,
                        is_active=True,
                    )
                    db.add(user)
                    db.flush()
                    user_id = user.id

                employee = Employee(
                    user_id=user_id,
                    employee_code=code,
                    first_name=first_name,
                    last_name=last_name,
                    email=email,
                    phone_number=phone_number,
                    department=department,
                    nationality=nationality,
                    gender=gender,
                    contract_start_date=contract_start,
                    contract_end_date=contract_end,
                    employment_status=EmploymentStatus.ACTIVE,
                )
                db.add(employee)
                db.flush()

            created_records.append(
                {
                    "row": row_num,
                    "employee_code": code,
                    "email": email,
                    "resident_login_created": create_login,
                }
            )

        except ValueError as err:
            errors.append({"row": row_num, "error": str(err)})

    if not dry_run:
        if errors and not created_records:
            db.rollback()
        else:
            db.commit()
    else:
        db.rollback()

    return {
        "dry_run": dry_run,
        "imported_count": len(created_records),
        "error_count": len(errors),
        "imported": created_records,
        "errors": errors,
    }
