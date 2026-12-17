"""Company persistence queries and creation using the caller's database session."""

from uuid import UUID
from sqlmodel import Session, select

from domain.enums import CompanyType

from repository.db_models import CompanyModel


class CompanyRepository:
    """Read and persist companies without committing transactions."""

    @staticmethod
    def get_by_id(session: Session, company_id: UUID) -> CompanyModel | None:
        """Find a company by ID."""
        return session.get(CompanyModel, company_id)

    @staticmethod
    def get_by_cif(session: Session, cif: str) -> CompanyModel | None:
        """Find a company by its exact CIF."""
        statement = select(CompanyModel).where(CompanyModel.cif == cif)
        return session.exec(statement).first()

    @staticmethod
    def create(
        session:		Session,
        cif:			str,
        business_name:	str,
        company_type:	CompanyType = CompanyType.SUPPLIER,
        commercial_name: str | None = None,
    ) -> CompanyModel:
        """Create and flush a company record without committing."""

        new_company = CompanyModel(
            cif				= cif,
            business_name	= business_name,
            type			= company_type,
            commercial_name	= commercial_name,
        )
        session.add(new_company)
        session.flush()
        return new_company
    