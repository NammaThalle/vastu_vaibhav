from app.cli.seed import load_catalog, seed_catalog
from app.models import CatalogItem


def test_seed_is_repeatable_and_keeps_edited_prices(session):
    total = len(load_catalog())
    already = session.query(CatalogItem).count()   # items the migrations add themselves
    assert seed_catalog(session) == total

    item = session.query(CatalogItem).filter_by(name="Toilet Blocker").one()
    item.unit_price = 1750
    session.commit()

    assert seed_catalog(session) == 0
    assert session.query(CatalogItem).count() == already + total
    assert session.get(CatalogItem, item.id).unit_price == 1750
