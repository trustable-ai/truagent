"""Unit tests, without a login: python3 -m unittest tests/test_agents.py"""

import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents/skills/create-agent"
sys.dont_write_bytecode = True


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


agent_run = load("agent_run", "packages/agents/news/agent_run.py")
news = load("news", "packages/agents/news/agent.py")
backend = load("backend", "packages/v1/agents/agents.py")
tool = load("tool", ".agents/skills/create-agent/scripts/agent.py")


class NoSuchKey(Exception):
    pass


class Bucket:
    exceptions = types.SimpleNamespace(NoSuchKey=NoSuchKey)

    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[Key] = Body

    def get_object(self, Bucket, Key):
        if Key not in self.objects:
            raise NoSuchKey()
        return {"Body": io.BytesIO(self.objects[Key])}

    def delete_object(self, Bucket, Key):
        del self.objects[Key]

    def list_objects_v2(self, Bucket, Prefix):
        keys = [k for k in self.objects if k.startswith(Prefix)]
        return {"Contents": [{"Key": k} for k in keys]} if keys else {}


def context():
    return types.SimpleNamespace(S3_CLIENT=Bucket(), S3_DATA="data")


def saved(ctx):
    return [json.loads(body) for body in ctx.S3_CLIENT.objects.values()]


class Saving(unittest.TestCase):
    def run_agent(self, agent, ctx=None, args=None, builder=()):
        ctx = ctx or context()
        return ctx, agent_run.run("test", builder, agent, args or {}, ctx)

    def test_result(self):
        ctx, out = self.run_agent(lambda a, ctx: {"title": "T", "content": "C"})
        self.assertRegex(out["saved"], r"^agents/test/\d{8}T\d{12}Z\.json$")
        run = saved(ctx)[0]
        self.assertEqual(
            (run["agent"], run["status"], run["title"], run["content"], run["error"]),
            ("test", "done", "T", "C", None),
        )

    def test_failures_are_saved_without_secrets(self):
        def agent(args, ctx):
            raise RuntimeError("s3cr3t-value refused by db://u:p@host for a/repository")

        args = {
            "GH_TOKEN": "s3cr3t-value",
            "DB_URL": "db://u:p@host",
            "REPOSITORY": "a/repository",
        }
        ctx, out = self.run_agent(agent, args=args)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(saved(ctx)[0]["error"], "*** refused by *** for a/repository")

    def test_empty_output_and_failed_service_are_failures(self):
        def broken(args, ctx):
            raise RuntimeError("no database")

        self.assertEqual(self.run_agent(lambda a, ctx: None)[1]["status"], "failed")
        _, out = self.run_agent(lambda a, ctx: "ok", builder=[broken])
        self.assertEqual(out["error"], "no database")

    def test_keeps_the_last_results(self):
        ctx = context()
        with mock.patch.object(agent_run, "KEEP", 3):
            keys = [self.run_agent(lambda a, ctx: "x", ctx)[1]["saved"] for _ in range(5)]
        self.assertEqual(sorted(ctx.S3_CLIENT.objects), keys[-3:])

    def test_every_agent_has_the_same_helper(self):
        expected = (SKILL / "template/agent_run.py").read_text()
        for copy in ROOT.glob("packages/agents/*/agent_run.py"):
            self.assertEqual(copy.read_text(), expected, copy)


class Reading(unittest.TestCase):
    def setUp(self):
        def function(name, **notes):
            return {"name": name, "annotations": [{"key": k, "value": v} for k, v in notes.items()]}

        functions = [
            function("plain", exec="python"),
            function("news", agent="news", description="Latest news"),
            function("bad", agent="../other"),
            function("odd", agent=True),
        ]
        patch = mock.patch.object(backend, "functions", lambda: functions)
        patch.start()
        self.addCleanup(patch.stop)
        self.ctx = context()
        self.id = "20260102T030405000000Z"
        for key, title in (
            ("agents/news/20260101T030405000000Z.json", "old"),
            (f"agents/news/{self.id}.json", "new"),
            ("agents/hidden/20260101T030405000000Z.json", "hidden"),
            ("private.json", "private"),
        ):
            body = {"time": "t", "status": "done", "title": title, "content": "C"}
            self.ctx.S3_CLIENT.objects[key] = json.dumps(body).encode()

    def get(self, **args):
        return backend.main(args, self.ctx)

    def test_only_annotated_functions(self):
        expected = [{"name": "news", "description": "Latest news"}]
        self.assertEqual(self.get(), {"agents": expected})

    def test_runs(self):
        runs = self.get(agent="news")["runs"]
        self.assertEqual([r["title"] for r in runs], ["new", "old"])
        self.assertNotIn("content", runs[0])
        self.assertEqual(self.get(agent="news", run=self.id)["run"]["content"], "C")

    def test_nothing_else_can_be_read(self):
        for name in ("hidden", "..", "", "news/", "../agents/news", ["news"]):
            self.assertIn("error", self.get(agent=name), name)
        for run in ("../../private", "", self.id + "/", "20200101T030405000000Z", {}):
            self.assertIn("error", self.get(agent="news", run=run), run)

    def test_more_than_one_page_of_functions(self):
        pages = [[{"name": str(i)} for i in range(200)], [{"name": "last"}]]
        module = load("fresh", "packages/v1/agents/agents.py")
        env = {"__OW_API_KEY": "u:p", "__OW_API_HOST": "http://api"}
        replies = [io.BytesIO(json.dumps(p).encode()) for p in pages]
        with mock.patch.dict(os.environ, env), mock.patch.object(
            module.urllib.request, "urlopen", side_effect=replies
        ) as opened:
            self.assertEqual(len(module.functions()), 201)
        self.assertIn("skip=200", opened.call_args.args[0].full_url)


RSS = b"""<rss><channel><title>A [site]</title>
<item><title>One *two*</title><link>https://example.com/1</link></item>
<item><title>Bad</title><link>javascript:alert(1)</link></item></channel></rss>"""
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>Blog</title><entry>
<title>Post</title><link rel="self" href="https://example.com/self"/>
<link href="https://example.com/post"/></entry></feed>"""


class News(unittest.TestCase):
    def test_feeds(self):
        replies = {"rss": RSS, "atom": ATOM}

        def read(url):
            if url == "down":
                raise OSError("timed out")
            return replies[url]

        with mock.patch.object(news, "FEEDS", ["rss", "atom", "down"]):
            with mock.patch.object(news, "read", read):
                out = news.main({})
        self.assertEqual(out["title"], "3 headlines")
        self.assertIn("## A \\[site\\]", out["content"])
        self.assertIn("- [One \\*two\\*](<https://example.com/1>)", out["content"])
        self.assertIn("- [Post](<https://example.com/post>)", out["content"])
        self.assertIn("Not available: timed out", out["content"])
        self.assertNotIn("javascript", out["content"])

    def test_all_feeds_down(self):
        with mock.patch.object(news, "read", side_effect=OSError("down")):
            with self.assertRaises(RuntimeError):
                news.main({})


class Tool(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.app = self.home / "myapp"
        self.app.mkdir()
        for name, value in {
            "ROOT": self.app, "AGENTS": self.app / "packages/agents",
            "APP": "myapp", "HERMES": self.home / ".hermes",
        }.items():
            patch = mock.patch.object(tool, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        for patch in (
            mock.patch.object(Path, "home", lambda: self.home),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def test_new(self):
        tool.new("repo-issues", "New issues of a repository")
        main = (self.app / "packages/agents/repo-issues/__main__.py").read_text()
        self.assertIn("#--annotation agent repo-issues\n", main)
        self.assertIn('#--annotation description "New issues of a repository"\n', main)
        self.assertIn("#--web false\n", main)
        self.assertNotIn("{{", main)
        compile(main, "main", "exec")
        with self.assertRaises(tool.Failure):
            tool.new("repo-issues", "again")

    def test_refused(self):
        for name in ("../x", "A", "a_b", "true", "-a", "a b", "a--b"):
            with self.assertRaises(tool.Failure, msg=name):
                tool.new(name, "ok")
        for text in ("", 'a "b"', "$HOME", "a\nb", "`id`"):
            with self.assertRaises(tool.Failure, msg=text):
                tool.new("ok", text)

    def test_other_app_logged_in(self):
        (self.home / ".wskprops").write_text("NAMESPACE=other\nAUTH=k\nAPIHOST=h\n")
        with self.assertRaisesRegex(tool.Failure, "not logged in to 'myapp'"):
            tool.login()

    def test_schedule_replaces_and_keeps_the_key_private(self):
        (self.home / ".wskprops").write_text(
            "NAMESPACE=myapp\nAUTH=u:key\nAPIHOST=http://h\n"
        )
        job = {"id": "old", "name": "truagent-myapp-news"}
        calls = []
        with (
            mock.patch.object(tool, "wait_deployed"),
            mock.patch.object(tool, "jobs", lambda: [job]),
            mock.patch.object(tool, "hermes", lambda *a: calls.append(a)),
        ):
            tool.schedule("news", "every 2h")
        self.assertEqual([c[0] for c in calls], ["create", "remove"])
        self.assertEqual(calls[1], ("remove", "old"))
        self.assertNotIn("u:key", str(calls))
        auth = self.home / ".hermes/truagent/myapp.auth"
        self.assertEqual(auth.stat().st_mode & 0o777, 0o600)
        script = (self.home / ".hermes/scripts/truagent-myapp-news.sh").read_text()
        self.assertNotIn("u:key", script)
        self.assertIn("'http://h/api/v1/namespaces/_/actions/agents/news?", script)

    def test_help(self):
        done = subprocess.run(
            [sys.executable, SKILL / "scripts/agent.py", "--help"], capture_output=True
        )
        self.assertEqual(done.returncode, 0)


if __name__ == "__main__":
    unittest.main()
