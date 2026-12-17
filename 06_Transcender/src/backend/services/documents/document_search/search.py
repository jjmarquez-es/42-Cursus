"""Document search within the authenticated user's access scope."""

import logging
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from fastapi import HTTPException
from sqlmodel import Session

from domain.enums import DocumentType, ProcessStatus
from domain.user import User, UserRole

from services.documents.contracts import DocumentListResponse, DocumentResponse, DocumentSortField

from repository.repositories.document import DocumentRepository


logger = logging.getLogger(__name__)


class DocumentSearchService:
    """Coordinate document access scope, search filters, and paginated responses."""

    @staticmethod
    def search(
        session:		Session,
        actor:			User,
        search_term:	str | None = None,
        document_type:	DocumentType | None = None,
        status:			ProcessStatus | None = None,
        start_date:		date | None = None,
        end_date:		date | None = None,
        sort_by:		DocumentSortField = "received_at",
        sort_order:		Literal["asc", "desc"] = "desc",
        skip:			int = 0,
        limit:			int = 20,
    ) -> DocumentListResponse:
        """Search documents within the user's access scope and return paginated results."""
        try:
            # USER can search only their own documents; other current roles retain global access.
            owner_id = actor.user_id if actor.role == UserRole.USER else None

            (received_from, received_before) = DocumentSearchService._build_received_range(start_date, end_date)

            # Delegate the filtered search to the repository.
            (rows, total) = DocumentRepository.search(
                session			= session,
                owner_id		= owner_id,
                search_term		= search_term,
                document_type	= document_type,
                status			= status,
                received_from	= received_from,
                received_before	= received_before,
                sort_by			= sort_by,
                sort_order		= sort_order,
                skip			= skip,
                limit			= limit )

            # Convert the selected rows to public response contracts.
            items 		= [DocumentResponse.model_validate(dict(row._mapping)) for row in rows]
            response 	= DocumentListResponse(items=items, total=total, skip=skip, limit=limit)
            return response
        
        except HTTPException:
            raise
        except Exception:
            logger.exception(f"Could not search documents. actor_id={actor.user_id}")
            raise

    @staticmethod
    def _build_received_range(start_date: date | None, end_date: date | None) -> tuple[datetime | None, datetime | None]:
        """Build an inclusive UTC start and an exclusive UTC end from optional dates."""

        # Start the interval at midnight UTC.
        received_from = None
        if start_date is not None:
            received_from = datetime.combine(start_date, time.min, tzinfo=timezone.utc)

        # End the interval at midnight UTC on the following day.
        # Preserve the unbounded upper limit for date.max to avoid overflowing the date range.
        received_before = None
        if end_date is not None and end_date < date.max:
            received_before = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc)

        return (received_from, received_before)
    