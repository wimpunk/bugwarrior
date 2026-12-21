import datetime
from unittest import mock

import pytest

from bugwarrior.services.logseq import LogseqClient, LogseqService

SERVICE_CLASS = LogseqService

SERVICE_CONFIG = {
    "service": "logseq",
    "host": "localhost",
    "port": 12315,
    "token": "TESTTOKEN",
}

BASE_URI = "logseq://graph/Test?block-id="


@pytest.fixture
def record():
    return {
        "properties": {
            "id": "67dae9ea-8e4d-4ad1-91dc-72aacc72a802",
            "duration": '{"TODO":[0,1699562197346]}',
        },
        "priority": "C",
        "properties-order": ["duration", "id"],
        "parent": {"id": 7083},
        "id": 7146,
        "uuid": "66699a83-3ee0-4edc-81c6-a24c9b80bec6",
        "path-refs": [
            {"id": 4},
            {"id": 10},
            {"id": 555},
            {"id": 559},
            {"id": 568},
            {"id": 1777},
            {"id": 7070},
        ],
        "content": (
            "DOING [#C] Do something http://example.com/page#NotATag `#code`"
            " #[[Test tag one]] #[[TestTagTwo]] #TestTagThree\n"
            "SCHEDULED: <2025-07-01 Tue>\n"
            "DEADLINE: <2025-07-31 Thu>\n"
            "id:: 67dae9ea-8e4d-4ad1-91dc-72aacc72a802\n"
            ":LOGBOOK:\n"
            "CLOCK: [2025-06-03 Tue 13:56:47]--[2025-06-03 Tue 13:56:49] =>  00:00:02\n"
            ":END:"
        ),
        "properties-text-values": {
            "duration": '{"TODO":[0,1699562197346]}',
            "id": "67dae9ea-8e4d-4ad1-91dc-72aacc72a802",
        },
        "marker": "DOING",
        "page": {"id": 7070},
        "left": {"id": 7109},
        "format": "markdown",
        "refs": [{"id": 4}, {"id": 10}, {"id": 555}, {"id": 568}],
    }


@pytest.fixture
def added_fields():
    """Return the fields that issues() adds to each Logseq block."""
    return {"graph": "Test", "page_title": "TestPageTitle"}


@pytest.fixture
def page():
    return {
        "updatedAt": 1751385600000,
        "journalDay": 20250701,
        "createdAt": 1751371200000,
        "id": 19,
        "name": "jul 1st, 2025",
        "uuid": "6692f0c1-f610-40e3-840f-ba763627de40",
        "journal?": True,
        "originalName": "Jul 1st, 2025",
        "file": {"id": 25},
        "format": "markdown",
    }


class TestLogseqIssue:
    @pytest.fixture
    def service(self, make_service):
        service = make_service()
        service.client = mock.MagicMock(spec=LogseqClient)
        return service

    def test_to_taskwarrior(self, service, record, added_fields):
        expected = {
            "annotations": [],
            "due": datetime.datetime(year=2025, month=7, day=31),
            "scheduled": datetime.datetime(year=2025, month=7, day=1),
            "wait": None,
            "status": "pending",
            "priority": "L",
            "project": added_fields["graph"],
            "tags": [],
            "logseqid": str(record["id"]),
            "logsequuid": record["uuid"],
            "logseqstate": record["marker"],
            "logseqtitle": "Do something http://example.com/page#NotATag `#code`"
            + " #【Test tag one】 #【TestTagTwo】 #TestTagThree",
            "logsequri": BASE_URI + record["uuid"],
            "logseqscheduled": datetime.datetime(year=2025, month=7, day=1),
            "logseqdeadline": datetime.datetime(year=2025, month=7, day=31),
            "logseqpage": "TestPageTitle",
        }

        actual = service.to_taskwarrior(record | added_fields).to_task_data()

        assert actual == expected

    def test_to_taskwarrior_float_id(self, service, record, added_fields):
        # Logseq may return the block id as a float (7146.0), which would
        # otherwise be stored as the string "7146.000000" and break the
        # unique key across syncs.
        record["id"] = float(record["id"])
        actual = service.to_taskwarrior(record | added_fields)

        assert actual.udas.id == "7146"

    def test_to_taskwarrior_with_tags(self, make_service, record, added_fields):
        overrides = {"import_labels_as_tags": "True"}
        service = make_service(**overrides)
        actual = service.to_taskwarrior(record | added_fields).to_task_data()
        assert actual["tags"] == ["Testtagone", "TestTagTwo", "TestTagThree"]

    def test_to_taskwarrior_todo(self, service, record, added_fields):
        record["content"] = "TODO test task in todo state\n"
        record["marker"] = "TODO"
        actual = service.to_taskwarrior(record | added_fields).to_task_data()
        assert actual["status"] == "pending"

    def test_to_taskwarrior_waiting(self, service, record, added_fields):
        record["content"] = "WAITING test task in waiting state\n"
        record["marker"] = "WAITING"
        actual = service.to_taskwarrior(record | added_fields).to_task_data()
        assert actual["status"] == "pending"
        assert actual["wait"] == LogseqService.SOMEDAY

    def test_to_taskwarrior_dates_with_time(self, service, record, added_fields):
        record["content"] = (
            "DOING test schedule and deadline dates with times\n"
            "SCHEDULED: <2025-07-01 Tue 12:30>\n"
            "DEADLINE: <2025-07-31 Thu 12:30>"
        )

        actual = service.to_taskwarrior(record | added_fields).to_task_data()

        scheduled = datetime.datetime(year=2025, month=7, day=1, hour=12, minute=30)
        deadline = datetime.datetime(year=2025, month=7, day=31, hour=12, minute=30)
        assert actual["scheduled"] == scheduled
        assert actual["due"] == deadline
        assert actual["logseqscheduled"] == scheduled
        assert actual["logseqdeadline"] == deadline

    def test_to_taskwarrior_dates_with_repeat(self, service, record, added_fields):
        record["content"] = (
            "DOING test schedule and deadline dates with times\n"
            "SCHEDULED: <2025-07-01 Tue 12:30 .+1d>\n"
            "DEADLINE: <2025-07-31 Thu .+1d>"
        )

        actual = service.to_taskwarrior(record | added_fields).to_task_data()

        scheduled = datetime.datetime(year=2025, month=7, day=1, hour=12, minute=30)
        deadline = datetime.datetime(year=2025, month=7, day=31)
        assert actual["scheduled"] == scheduled
        assert actual["due"] == deadline
        assert actual["logseqscheduled"] == scheduled
        assert actual["logseqdeadline"] == deadline

    def test_issues(self, service, record, added_fields, page):
        service.client.get_graph_name.return_value = added_fields["graph"]
        service.client.is_db_graph.return_value = False
        service.client.get_issues.return_value = [[record]]
        service.client.get_page.return_value = page
        task = next(service.issues())

        expected = {
            "annotations": [],
            "description": f"(bw)#{record['id']}"
            + " - Do something http://example.com/pag"
            + " .. "
            + BASE_URI
            + record["uuid"],
            "due": datetime.datetime(year=2025, month=7, day=31),
            "scheduled": datetime.datetime(year=2025, month=7, day=1),
            "wait": None,
            "status": "pending",
            "priority": "L",
            "project": added_fields["graph"],
            "tags": [],
            "logseqid": str(record["id"]),
            "logsequuid": record["uuid"],
            "logseqstate": record["marker"],
            "logseqtitle": "Do something http://example.com/page#NotATag `#code`"
            + " #【Test tag one】 #【TestTagTwo】 #TestTagThree",
            "logsequri": BASE_URI + record["uuid"],
            "logseqscheduled": datetime.datetime(year=2025, month=7, day=1),
            "logseqdeadline": datetime.datetime(year=2025, month=7, day=31),
            "logseqpage": "Jul 1st, 2025",
        }

        assert task.to_task_data() == expected

    def test_issues_db_graph(self, service, added_fields):
        service.client.get_graph_name.return_value = added_fields["graph"]
        service.client.is_db_graph.return_value = True
        service.client.get_db_issues.return_value = [
            {
                "id": 7146,
                "uuid": "66699a83-3ee0-4edc-81c6-a24c9b80bec6",
                "content": "Do something",
                "marker": "TODO",
                "page_title": "Jul 1st, 2025",
                "priority": "A",
                "db_scheduled": None,
                "db_deadline": datetime.datetime(2025, 7, 31),
            }
        ]

        task = next(service.issues()).to_task_data()

        assert task["status"] == "pending"
        assert task["priority"] == "H"
        assert task["due"] == datetime.datetime(2025, 7, 31)
        assert task["logseqpage"] == "Jul 1st, 2025"
        service.client.get_page.assert_not_called()

    def test_issues_db_graph_skips_empty_title(self, service, added_fields):
        # A TODO block with no text would otherwise produce an empty description
        service.client.get_graph_name.return_value = added_fields["graph"]
        service.client.is_db_graph.return_value = True
        service.client.get_db_issues.return_value = [
            {
                "id": 7147,
                "uuid": "6b268963-d8a2-4974-bf0d-71c9c8b64f81",
                "content": "",
                "marker": "TODO",
                "page_title": "2024-11-04",
                "priority": None,
                "db_scheduled": None,
                "db_deadline": None,
            },
            {
                "id": 7146,
                "uuid": "66699a83-3ee0-4edc-81c6-a24c9b80bec6",
                "content": "Do something",
                "marker": "TODO",
                "page_title": "Jul 1st, 2025",
                "priority": None,
                "db_scheduled": None,
                "db_deadline": None,
            },
        ]

        tasks = [task.to_task_data() for task in service.issues()]

        assert [task["logseqtitle"] for task in tasks] == ["Do something"]

    def test_to_taskwarrior_db_record(self, service, added_fields):
        # DB graph titles have no state prefix and dates come from properties
        record = {
            "id": 7146,
            "uuid": "66699a83-3ee0-4edc-81c6-a24c9b80bec6",
            "content": "Do something #TestTag",
            "marker": "DOING",
            "page_title": "Jul 1st, 2025",
            "priority": None,
            "db_scheduled": datetime.datetime(2025, 7, 1),
            "db_deadline": None,
        }

        actual = service.to_taskwarrior(record | added_fields).to_task_data()

        assert actual["logseqtitle"] == "Do something #TestTag"
        assert actual["status"] == "pending"
        assert actual["scheduled"] == datetime.datetime(2025, 7, 1)
        assert actual["due"] is None


class TestLogseqClientDbIssues:
    def test_get_db_issues_normalizes_rows(self):
        client = LogseqClient(host="localhost", port=12315, token="t", filter="")
        client._datascript_query = mock.MagicMock(
            side_effect=[
                [
                    [
                        7146,
                        "uuid-1",
                        "Do it",
                        ":logseq.property/status.doing",
                        "Jul 1st",
                        1751328000000,
                        0,
                    ],
                    [
                        7147,
                        "uuid-2",
                        "Later",
                        ":logseq.property/status.backlog",
                        "Jul 2nd",
                        0,
                        0,
                    ],
                ],
                [[7146, ":logseq.property/priority.low"]],
            ]
        )

        records = client.get_db_issues()

        assert records[0]["marker"] == "DOING"
        assert records[0]["priority"] == "C"
        assert records[0]["db_scheduled"] == datetime.datetime(2025, 7, 1)
        assert records[0]["db_deadline"] is None
        assert records[1]["marker"] == "BACKLOG"
        assert records[1]["priority"] is None
        assert records[1]["db_scheduled"] is None
