"""Offline tests for Job Discovery. Run with: python -m unittest discover -s tests"""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from medhai_app.discovery import companies, engine, http
from medhai_app.discovery.companies import Board, parse_board_spec
from medhai_app.discovery.directory import directory_board, directory_boards
from medhai_app.discovery.eligibility import LEVEL_MANAGER, seniority
from medhai_app.discovery.engine import carry_over, postprocess, refresh_saved
from medhai_app.discovery.filters import SearchQuery, wants_us_only
from medhai_app.discovery.links import best_link, classify_url
from medhai_app.discovery.models import Job
from medhai_app.discovery.quality import assess_job
from medhai_app.discovery.search_apis import _google_terms
from medhai_app.discovery.store import DiscoveryStore

RESUME = "Engineer with 9+ years of experience. Java, Spring Boot, AWS, Kafka, Docker, Kubernetes, React, SQL, Jenkins"
FILL = " We build reliable products for our customers." * 20
NOW = datetime.now(timezone.utc)


def job(title="Java Developer", company="Acme Bank", **kw):
    kw.setdefault("source", "Workday")
    kw.setdefault("location", "Dallas, TX")
    kw.setdefault("posted", NOW)
    kw.setdefault("description", "Java, Spring Boot, AWS, Kafka, Docker and SQL. More Java." + FILL)
    kw.setdefault("url", f"https://acme.wd1.myworkdayjobs.com/x/{title}{kw['location']}")
    return Job(title=title, company=company, **kw)


class LinkNameTests(unittest.TestCase):
    def test_relister_on_an_unknown_address_is_caught_by_name(self):
        for source, url, want in (
            ("Google Jobs · Talents By Vaia", "https://1012.unknown-host.me/job/1", "aggregator"),
            ("Google Jobs · Acme Bank", "https://careers.acmebank.com/1", "direct"),
            ("Google Jobs · Some Site", "https://unknown-host.me/1", ""),
        ):
            j = job(source=source, url=url)
            refresh_saved([j])
            self.assertEqual(j.link_kind, want, source)

    def test_covid_era_ad_is_flagged(self):
        old = job(description="Java role. Remote until Covid is resolved." + FILL)
        self.assertIn("ghost", assess_job(old).quality_flags)
        self.assertNotIn("ghost", assess_job(job(description="Java. Covid vaccination required." + FILL)).quality_flags)


class PaceTests(unittest.TestCase):
    def test_pace_recovers_after_a_throttle(self):
        gate = http._Gate(0.1, 2)
        gate.throttled(0)
        self.assertGreater(gate.interval, 0.1)
        for _ in range(http.SPEED_UP_AFTER * 3):
            gate.ok()
        self.assertEqual(gate.interval, 0.1)


class TimeLimitTests(unittest.TestCase):
    def test_unreached_employers_keep_results_and_go_first_next_time(self):
        boards = [Board(ats="workday", slug=n, name=n) for n in ("fast", "slow")]
        order = []

        def fetch(board, query, cancel):
            order.append(board.name)
            if board.name == "slow" and cancel.wait(5):
                raise http.Cancelled()
            return [job(company=board.name)]

        with tempfile.TemporaryDirectory() as d, mock.patch.object(engine, "directory_boards", lambda: boards), \
                mock.patch.object(engine, "fetch_board", fetch), mock.patch.object(engine, "MAX_WORKERS", 1), \
                mock.patch.object(engine, "SEARCH_SECONDS", 0.3):
            store = DiscoveryStore(Path(d) / "s.json")
            settings = engine.SourceSettings(enabled={engine.SOURCE_DIRECTORY})
            result = engine.run_discovery(SearchQuery(keywords=["java"]), settings, store)
            self.assertEqual([j.company for j in result.jobs], ["fast"])
            self.assertFalse(result.cancelled)
            self.assertEqual([r.label for r in result.reports if r.note == engine.NOT_REACHED], ["slow (Workday)"])
            order.clear()
            engine.run_discovery(SearchQuery(keywords=["java"]), settings, store)
            self.assertEqual(order[0], "slow")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = DiscoveryStore(Path(self.tmp.name) / "store.json")

    def run_jobs(self, jobs, **q):
        self.funnel = {}
        query = SearchQuery(keywords=["java"], locations=["US"], **q)
        return postprocess(jobs, query, self.store, RESUME, set(), set(), self.funnel)


class Filtering(Base):
    def test_strong_fit_with_one_mention_is_kept(self):
        jd = "Must have expert Java, Spring Boot, AWS, Kafka, Docker, SQL." + FILL
        self.assertEqual(len(self.run_jobs([job("Senior Full Stack Developer", description=jd)])), 1)
        self.assertEqual(self.run_jobs([job("Security Engineer", description=jd)]), [])
        self.assertEqual(self.funnel, {"keyword_weak": 1})

    def test_off_target_is_dropped_and_can_be_kept(self):
        jd = "C++, Rust, Go lang, Perl, MATLAB. Java a plus, Java tools." + FILL
        self.assertEqual(self.run_jobs([job("Senior Software Engineer", description=jd)]), [])
        self.assertEqual(self.funnel, {"off_target": 1})
        self.assertEqual(len(self.run_jobs([job("Senior Software Engineer", description=jd)], skip_off_target=False)), 1)

    def test_mass_posting_is_spam_but_employers_are_not(self):
        cities = ["Dallas, TX", "Austin, TX", "Tampa, FL", "Reston, VA"]
        def many(source, url):
            return [job(source=source, location=c, url=url + c) for c in cities]
        self.assertEqual(self.run_jobs(many("Google Jobs", "https://www.dice.com/")), [])
        self.assertEqual(self.funnel, {"spam": 4})
        self.assertEqual(len(self.run_jobs(many("Workday", "https://acme.wd1.myworkdayjobs.com/"))), 4)

    def test_training_ad_is_spam(self):
        jd = "Java. We've helped thousands of candidates land full-time jobs." + FILL
        self.assertEqual(self.run_jobs([job(source="Google Jobs", url="https://www.monster.com/1", description=jd)]), [])
        self.assertEqual(self.funnel, {"spam": 1})

    def test_board_copy_of_employer_posting_is_dropped(self):
        out = self.run_jobs([job(source="We Work Remotely", location="Remote (USA)", url="https://weworkremotely.com/1"),
                             job()])
        self.assertEqual([j.source for j in out], ["Workday"])

    def test_bank_grades_are_not_managers(self):
        self.assertNotEqual(seniority("Java Developer, Assistant Vice President"), LEVEL_MANAGER)
        self.assertEqual(seniority("Manager of Software Engineering"), LEVEL_MANAGER)
        self.assertEqual(seniority("Vice President, Operations"), LEVEL_MANAGER)


class SavedResults(Base):
    def test_old_results_get_a_link_kind(self):
        jobs = [job(source="Jooble · Lensa.com", url="https://jooble.org/1"),
                job(source="Google Jobs · Adzuna", url="https://www.adzuna.com/1"),
                job(source="Workday")]
        refresh_saved(jobs)
        self.assertEqual([j.link_kind for j in jobs], ["aggregator", "aggregator", "direct"])
        self.assertEqual(SearchQuery().live_reject_reason(jobs[0]), "aggregator")

    def test_carry_over(self):
        query = SearchQuery(keywords=["java"], max_age_days=7)
        def seen(title, **kw):
            j = job(title, **kw)
            j.title_hit, j.is_new = "Java" in title, True
            return j
        applied = seen("Java Applied"); applied.applied = True
        previous = [seen("Java Open"), applied, seen("Java Again"), seen("Python Developer"),
                    seen("Java Old", posted=NOW - timedelta(days=9))]
        kept = carry_over(previous, [job("Java Again")], query)
        self.assertEqual([(j.title, j.is_new) for j in kept], [("Java Open", False)])


class Sources(unittest.TestCase):
    def test_directory_specs_round_trip(self):
        boards = directory_boards()
        self.assertEqual(len({b.name for b in boards}), len(boards), "duplicate employer names")
        for b in boards:
            parsed = parse_board_spec(b.to_spec())
            self.assertIsInstance(parsed, Board, b.name)
            self.assertEqual((parsed.ats, parsed.slug, parsed.host, parsed.site), (b.ats, b.slug, b.host, b.site))
        self.assertEqual(directory_board("capital one").ats, "workday")
        self.assertIsNone(directory_board("No Such Company"))

    def test_place(self):
        q = SearchQuery(locations=["US"])
        self.assertEqual(companies._place(q, ["Pune, India", "Tampa, FL", "Rome, Italy"]), "Tampa, FL (+2 others)")
        self.assertEqual(companies._place(q, ["Sysco Corporate"], "United States of America"),
                         "Sysco Corporate, United States")

    def test_us_facet_is_found_when_nested(self):
        facets = [{"facetParameter": "locationMainGroup", "values": [
            {"facetParameter": "locationCountry", "values": [{"descriptor": "India", "id": "i"},
                                                             {"descriptor": "United States of America", "id": "u"}]}]}]
        self.assertEqual(companies._us_facet(facets), {"locationCountry": ["u"]})
        self.assertTrue(wants_us_only(["US"]))
        self.assertFalse(wants_us_only(["US", "Canada"]))
        self.assertFalse(wants_us_only([]))

    def test_links(self):
        self.assertEqual(classify_url("https://jpmc.fa.oraclecloud.com/x"), "direct")
        self.assertEqual(classify_url("https://jobs.netflix.com/1", "Netflix"), "direct")
        url, kind, _ = best_link([("Lensa", "https://lensa.com/1"), ("Dice", "https://www.dice.com/1")])
        self.assertEqual((url, kind), ("https://www.dice.com/1", "board"))

    def test_google_terms(self):
        self.assertEqual(_google_terms(SearchQuery(keywords=["java"])), ["java developer", "java software engineer"])
        self.assertEqual(_google_terms(SearchQuery(keywords=["data engineer"])), ["data engineer"])


if __name__ == "__main__":
    unittest.main()
