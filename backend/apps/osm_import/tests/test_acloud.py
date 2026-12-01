import pytest
from django.core.management import CommandError, call_command

from apps.buildings.models import AccessibilityFeature
from apps.core.choices import DataSource, TriState
from apps.core.models import CoverageArea
from apps.osm_import import acloud
from apps.osm_import.acloud import (
    AccessibilityCloudClient,
    AccessibilityCloudError,
    analyse_area,
)

pytestmark = pytest.mark.django_db
TOKEN = "test-token-not-real"


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, pages, status=200):
        self.pages, self.status, self.calls = list(pages), status, []

    def get(self, url, params=None, **kw):
        self.calls.append(params)
        return FakeResponse(self.status, self.pages.pop(0) if self.pages else {"features": []})


def feat(lng, lat, wheel=True, original="", name="Place"):
    props = {"name": name, "sourceId": "src1", "originalId": original}
    if wheel is not None:
        props["accessibility"] = {"accessibleWith": {"wheelchair": wheel}}
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lng, lat]}, "properties": props}


RELATED = {"sources": {"src1": {"name": "OpenStreetMap via Wheelmap", "licenseId": "l1"}},
           "licenses": {"l1": {"shortName": "ODbL"}}}


@pytest.fixture
def cbd(coverage_areas):
    return CoverageArea.objects.get(slug="nairobi-cbd")


def test_needs_a_token(settings):
    settings.ACCESSIBILITY_CLOUD_TOKEN = ""
    with pytest.raises(AccessibilityCloudError, match="ACCESSIBILITY_CLOUD_TOKEN"):
        AccessibilityCloudClient()
    with pytest.raises(CommandError, match="ACCESSIBILITY_CLOUD_TOKEN"):
        call_command("check_accessibility_cloud")


def test_sorts_ratings_into_known_gap_and_new(cbd, make_building):
    c = cbd.boundary.centroid
    known = make_building(name="Known", lat=c.y, lng=c.x, coverage_area=cbd,
                          source=DataSource.OSM, osm_type="node", osm_id=1)
    AccessibilityFeature.objects.create(building=known, feature_type="step_free_entrance",
                                        value_state=TriState.YES, source=DataSource.OSM)
    make_building(name="Gap", lat=c.y, lng=c.x + 0.002, coverage_area=cbd,
                  source=DataSource.OSM, osm_type="way", osm_id=55)
    page = {"features": [
        feat(c.x, c.y, original="node/1"),                       # already known
        feat(c.x + 0.0021, c.y, False, original="osm:way:55"),   # matched by OSM id, fills a gap
        feat(c.x - 0.003, c.y, name="Brand new"),                # nothing nearby
        feat(c.x, c.y + 0.003, wheel=None),                      # no rating: ignored
        feat(36.0, -1.0),                                        # outside the area
    ], "related": RELATED}
    client = AccessibilityCloudClient(token=TOKEN, session=FakeSession([page]))
    r = analyse_area(cbd, client)
    assert (r.in_area, r.rated, r.already_known, r.fills_gap, r.new_place) == (4, 3, 1, 1, 1)
    assert r.by_source["OpenStreetMap via Wheelmap"] == 3
    assert r.licences == {"ODbL"}
    assert any("fills a gap at Gap" in e for e in r.examples)
    assert any(e.startswith("Brand new") for e in r.examples)
    params = client.session.calls[0]
    assert params["appToken"] == TOKEN and float(params["accuracy"]) <= 10_000


def test_pages_through_results(cbd, monkeypatch):
    monkeypatch.setattr(acloud, "PAGE_SIZE", 2)
    c = cbd.boundary.centroid
    pages = [{"features": [feat(c.x, c.y), feat(c.x, c.y)]}, {"features": [feat(c.x, c.y)]}]
    session = FakeSession(pages)
    r = analyse_area(cbd, AccessibilityCloudClient(token=TOKEN, session=session))
    assert r.rated == 3
    assert [p["skip"] for p in session.calls] == [0, 2]


def test_rejected_token_never_echoes_it(cbd):
    client = AccessibilityCloudClient(token=TOKEN, session=FakeSession([], status=401))
    with pytest.raises(AccessibilityCloudError) as exc:
        analyse_area(cbd, client)
    assert "401" in str(exc.value) and TOKEN not in str(exc.value)


def test_command_reports_without_writing(cbd, settings, monkeypatch, capsys):
    settings.ACCESSIBILITY_CLOUD_TOKEN = TOKEN
    c = cbd.boundary.centroid
    monkeypatch.setattr(acloud.requests, "Session", lambda: FakeSession([{"features": [feat(c.x, c.y, name="Clinic")], "related": RELATED}]))
    from apps.buildings.models import Building
    before = Building.objects.count()
    call_command("check_accessibility_cloud", area="nairobi-cbd")
    out = capsys.readouterr().out
    assert "places we don't have at all: 1" in out
    assert "would add value" in out and "Nothing was changed" in out
    assert Building.objects.count() == before
