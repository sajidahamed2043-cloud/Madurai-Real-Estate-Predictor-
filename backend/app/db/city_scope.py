"""City ownership for ORM records, including request-local read/write guards."""
from sqlalchemy import String, event, select, text
from sqlalchemy.orm import Mapped, Session, mapped_column, with_loader_criteria

from city_packs.scope import city_context


class CityScoped:
    city_id: Mapped[str] = mapped_column(
        String(64), nullable=False, default=lambda: city_context.get(),
        server_default=text("'madurai'"), index=True,
    )


@event.listens_for(Session, "do_orm_execute")
def scope_selects(state):
    if state.is_select:
        city = city_context.get()
        state.statement = state.statement.options(
            with_loader_criteria(CityScoped, lambda cls: cls.city_id == city, include_aliases=True)
        )


@event.listens_for(Session, "before_flush")
def guard_writes(session, flush_context, instances):
    city = city_context.get()
    for row in session.new.union(session.dirty).union(session.deleted):
        if isinstance(row, CityScoped) and row.city_id not in (None, city):
            raise ValueError("Record belongs to another city.")
        locality_id = getattr(row, "locality_id", None)
        if locality_id is not None:
            from app.models.locality import Locality
            owner = session.connection().execute(
                select(Locality.__table__.c.city_id).where(Locality.__table__.c.id == locality_id)
            ).scalar_one_or_none()
            if owner is not None and owner != city:
                raise ValueError("Locality belongs to another city.")
