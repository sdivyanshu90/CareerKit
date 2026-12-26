"""Private storage, atomic version history and forward-only schema migrations."""

import hashlib
import json
import os
import shutil
import sqlite3
import stat
import tempfile
from collections import defaultdict
from contextlib import closing, contextmanager
from pathlib import Path

from platformdirs import user_data_path

from careerkit.freehire_links import listing_url
from careerkit.models import Job, Profile, Status, SubmissionReceipt, now

SCHEMA_VERSION = 5


def data_dir() -> Path:
    return (
        Path(os.environ.get("CAREERKIT_HOME", user_data_path("careerkit", appauthor=False)))
        .expanduser()
        .absolute()
    )


def private_dir(path: Path) -> Path:
    if any(p.is_symlink() for p in [path, *path.parents]):
        raise ValueError("Private storage must not be a symlink")
    existed = path.exists()
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not existed and os.name != "nt":
        path.chmod(0o700)
    return path


def write_private(path: Path, text: str, *, replace: bool = True) -> None:
    """Atomic private file replacement; never follow a destination symlink."""
    import tempfile

    private_dir(path.parent)
    if path.is_symlink():
        raise ValueError("Refusing symlink output")
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".careerkit-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
        if replace:
            os.replace(tmp, path)
        else:
            os.link(tmp, path)  # Atomically refuse an existing output, including on retry.
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def validate_storage_root(root: Path | None = None) -> Path:
    selected = Path(os.path.abspath((root or data_dir()).expanduser()))
    source_root = Path(__file__).resolve().parents[2]
    broad_roots = {Path.home().absolute(), Path(tempfile.gettempdir()).absolute()}
    enclosing_repo = any(
        (parent / ".git").exists() and parent not in broad_roots
        for parent in [selected, *selected.parents]
    )
    if (
        enclosing_repo
        or (selected / ".git").exists()
        or ((source_root / ".git").exists() and selected.is_relative_to(source_root))
    ):
        raise ValueError("Runtime data must be outside the source checkout; set CAREERKIT_HOME")
    if any(p.is_symlink() for p in [selected, *selected.parents]):
        raise ValueError("Private storage must not be a symlink")
    return selected


def check_database_path(path: Path) -> None:
    for candidate in (path, *(Path(str(path) + suffix) for suffix in ("-journal", "-wal", "-shm"))):
        if candidate.is_symlink():
            raise ValueError("Refusing symlink database or sidecar")
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            continue  # SQLite may remove a journal between filesystem checks.
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Database and sidecars must be regular files without hardlinks")


def _canonical_digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def _migrate(db: sqlite3.Connection, version: int) -> None:
    """Apply forward-only migrations on an open connection."""
    if version == 0:
        migration = """
            CREATE TABLE profiles (revision INTEGER PRIMARY KEY, data TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE jobs (id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL UNIQUE, data TEXT NOT NULL);
            CREATE TABLE applications (job_id TEXT PRIMARY KEY REFERENCES jobs(id), status TEXT NOT NULL,
                applied_at TEXT, follow_up TEXT, interview_stage TEXT, outcome TEXT);
            CREATE TABLE events (id INTEGER PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs(id),
                at TEXT NOT NULL, status TEXT NOT NULL, note TEXT NOT NULL);
            CREATE TABLE evaluations (id INTEGER PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs(id),
                data TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE packages (job_id TEXT NOT NULL REFERENCES jobs(id), version INTEGER NOT NULL,
                data TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(job_id,version));
            CREATE TABLE reviews (id INTEGER PRIMARY KEY, job_id TEXT NOT NULL, version INTEGER NOT NULL,
                data TEXT NOT NULL, created TEXT NOT NULL,
                FOREIGN KEY(job_id,version) REFERENCES packages(job_id,version));
            PRAGMA user_version=1;
        """
        for statement in migration.split(";"):
            if statement.strip():
                db.execute(statement)
        version = 1
    if version < 2:
        columns = {row[1] for row in db.execute("PRAGMA table_info(events)")}
        if "details" not in columns:
            db.execute("ALTER TABLE events ADD COLUMN details TEXT NOT NULL DEFAULT '{}'")
        db.execute("PRAGMA user_version=2")
        version = 2
    if version < 3:
        db.execute("""CREATE TABLE IF NOT EXISTS job_revisions (
            job_id TEXT NOT NULL REFERENCES jobs(id), version INTEGER NOT NULL,
            data TEXT NOT NULL, at TEXT NOT NULL, reason TEXT NOT NULL,
            PRIMARY KEY(job_id, version))""")
        db.execute(
            "INSERT OR IGNORE INTO job_revisions SELECT id,1,data,?,? FROM jobs",
            (now(), "Existing posting at schema migration"),
        )
        db.execute("PRAGMA user_version=3")
        version = 3
    if version < 4:
        db.execute("""CREATE TABLE IF NOT EXISTS submission_receipts (
            id INTEGER PRIMARY KEY,
            job_id TEXT NOT NULL REFERENCES jobs(id),
            package_version INTEGER,
            channel TEXT NOT NULL,
            kind TEXT NOT NULL,
            value TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            observed_at TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            created TEXT NOT NULL,
            UNIQUE(job_id, sha256))""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_receipts_job ON submission_receipts(job_id)")
        db.execute("PRAGMA user_version=4")
    if version < 5:
        db.execute(
            """CREATE TABLE IF NOT EXISTS watched_boards(provider TEXT,board TEXT,reason TEXT,source TEXT,checked TEXT,PRIMARY KEY(provider,board))"""
        )
        db.execute(
            """CREATE TABLE IF NOT EXISTS watched_postings(provider TEXT,board TEXT,url TEXT,digest TEXT,data TEXT,run TEXT,change TEXT,last_seen TEXT,PRIMARY KEY(provider,board,url,run))"""
        )
        db.execute("CREATE INDEX IF NOT EXISTS idx_watched_run ON watched_postings(run)")
        db.execute("PRAGMA user_version=5")


class Store:
    def __init__(self, root: Path | None = None):
        selected = validate_storage_root(root)
        self.root = private_dir(selected)
        if os.name != "nt":
            self.root.chmod(0o700)
        self.path = self.root / "careerkit.sqlite3"
        check_database_path(self.path)
        # Create with private permissions before SQLite opens it.
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(fd)
        if os.name != "nt":
            self.path.chmod(0o600)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            # Serialize marker repairs with initialization. Windows cannot replace
            # a file that another process has open for reading.
            marker = self.root / ".gitignore"
            if marker.is_symlink():
                raise ValueError("Refusing symlink output")
            if not marker.is_file() or marker.read_bytes() not in (b"*\n", b"*\r\n"):
                write_private(marker, "*\n")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise ValueError("Database is newer than CareerKit; upgrade the application")
            _migrate(db, version)

    @contextmanager
    def connect(self):
        validate_storage_root(self.root)
        check_database_path(self.path)
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def optional_profile(self) -> Profile | None:
        with self.connect() as db:
            row = db.execute("SELECT data FROM profiles ORDER BY revision DESC LIMIT 1").fetchone()
        return Profile.model_validate_json(row[0]) if row else None

    def profile(self) -> Profile:
        profile = self.optional_profile()
        if profile is None:
            raise ValueError("No profile. Run career profile import or career profile load first.")
        return profile

    def save_profile(self, profile: Profile) -> Profile:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            revision = db.execute("SELECT COALESCE(MAX(revision),0)+1 FROM profiles").fetchone()[0]
            profile = profile.model_copy(update={"revision": revision})
            db.execute(
                "INSERT INTO profiles VALUES (?,?,?)", (revision, profile.model_dump_json(), now())
            )
        return profile

    def save_job(self, job: Job) -> tuple[Job, bool]:
        from careerkit.jobs import fingerprint

        key = fingerprint(job)
        old_key = fingerprint(job, legacy_url=True)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = None
            rows = db.execute(
                "SELECT fingerprint,data FROM jobs WHERE fingerprint IN (?,?) "
                "ORDER BY fingerprint=? DESC",
                (key, old_key, key),
            ).fetchall()
            for stored_key, data in rows:
                try:
                    previous = Job.model_validate_json(data)
                except ValueError:
                    if stored_key == key:
                        raise ValueError("The saved posting is unreadable")
                    continue  # A damaged legacy hub row cannot identify a specific role.
                previous_key = fingerprint(previous)
                if previous_key != stored_key and key in (stored_key, previous_key):
                    # Repair only the lookup index. The job ID and all revisions,
                    # applications, approvals and receipts stay attached to their original row.
                    db.execute(
                        "UPDATE jobs SET fingerprint=? WHERE fingerprint=?",
                        (previous_key, stored_key),
                    )
                if previous_key == key:
                    existing = previous
                    break
            if existing is not None:
                # Retrieval timestamps and URL aliases do not change job requirements.
                ignored = {"id", "retrieved_at", "source_url"}
                if existing.model_dump(exclude=ignored) == job.model_dump(exclude=ignored):
                    # G10: freshness is separate from revision. An unchanged
                    # re-import records a check event; the content snapshot,
                    # approvals and dependency digests remain untouched.
                    db.execute(
                        "INSERT INTO events(job_id,at,status,note,details) "
                        "SELECT job_id,?,status,?,? FROM applications WHERE job_id=?",
                        (
                            now(),
                            "Posting re-checked; content unchanged",
                            json.dumps({"checked": now(), "revision": "unchanged"}),
                            existing.id,
                        ),
                    )
                    return existing, False
                job = job.model_copy(update={"id": existing.id})
                db.execute("UPDATE jobs SET data=? WHERE id=?", (job.model_dump_json(), job.id))
                self._record_job_revision(db, job, "Posting changed on reimport")
                db.execute(
                    "INSERT INTO events(job_id,at,status,note) "
                    "SELECT job_id,?,status,? FROM applications WHERE job_id=?",
                    (
                        now(),
                        "Posting changed on reimport; review changes and create a new draft",
                        job.id,
                    ),
                )
                return job, False
            db.execute("INSERT INTO jobs VALUES (?,?,?)", (job.id, key, job.model_dump_json()))
            db.execute(
                "INSERT INTO applications(job_id,status) VALUES (?,?)", (job.id, Status.discovered)
            )
            db.execute(
                "INSERT INTO events(job_id,at,status,note) VALUES (?,?,?,?)",
                (job.id, now(), Status.discovered, "Imported"),
            )
            self._record_job_revision(db, job, "Imported")
        return job, True

    @staticmethod
    def _record_job_revision(db, job: Job, reason: str):
        version = db.execute(
            "SELECT COALESCE(MAX(version),0)+1 FROM job_revisions WHERE job_id=?", (job.id,)
        ).fetchone()[0]
        db.execute(
            "INSERT INTO job_revisions VALUES (?,?,?,?,?)",
            (job.id, version, job.model_dump_json(), now(), reason),
        )

    def job_history(self, job_id: str) -> list[dict]:
        self.job(job_id)
        with self.connect() as db:
            return [
                {
                    "version": row["version"],
                    "at": row["at"],
                    "reason": row["reason"],
                    "job": json.loads(row["data"]),
                }
                for row in db.execute(
                    "SELECT * FROM job_revisions WHERE job_id=? ORDER BY version", (job_id,)
                )
            ]

    def job(self, job_id: str) -> Job:
        with self.connect() as db:
            row = db.execute("SELECT data FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row:
            raise ValueError(f"Unknown job: {job_id}")
        return Job.model_validate_json(row[0])

    def update_job(self, job: Job) -> Job:
        from careerkit.jobs import fingerprint

        self.job(job.id)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "UPDATE jobs SET fingerprint=?,data=? WHERE id=?",
                (fingerprint(job), job.model_dump_json(), job.id),
            )
            self._record_job_revision(db, job, "Posting fields corrected")
            db.execute(
                "INSERT INTO events(job_id,at,status,note) SELECT job_id,?,status,? FROM applications WHERE job_id=?",
                (
                    now(),
                    "Posting fields corrected; previous evaluations and drafts retain their snapshots",
                    job.id,
                ),
            )
        return job

    def jobs(self) -> list[Job]:
        with self.connect() as db:
            return [
                Job.model_validate_json(r[0])
                for r in db.execute("SELECT data FROM jobs ORDER BY rowid")
            ]

    def status(
        self,
        job_id: str,
        status: Status,
        note="",
        follow_up=None,
        interview_stage=None,
        outcome=None,
    ):
        self.job(job_id)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if (
                status == Status.applied
                and db.execute(
                    "SELECT 1 FROM events WHERE job_id=? AND CASE WHEN json_valid(details) THEN "
                    "json_extract(details,'$.workflow')='portal-submission-v1' END "
                    "AND NOT EXISTS (SELECT 1 FROM submission_receipts WHERE job_id=?) LIMIT 1",
                    (job_id, job_id),
                ).fetchone()
            ):
                raise ValueError(
                    "Record candidate-supplied employer confirmation with applications receipt add"
                )
            db.execute(
                "UPDATE applications SET status=?, applied_at=CASE WHEN ?='applied' THEN COALESCE(applied_at,?) ELSE applied_at END, follow_up=COALESCE(?,follow_up), interview_stage=COALESCE(?,interview_stage), outcome=COALESCE(?,outcome) WHERE job_id=?",
                (status, status, now(), follow_up, interview_stage, outcome, job_id),
            )
            db.execute(
                "INSERT INTO events(job_id,at,status,note,details) VALUES (?,?,?,?,?)",
                (
                    job_id,
                    now(),
                    status,
                    note,
                    json.dumps(
                        dict(
                            db.execute(
                                "SELECT applied_at,follow_up,interview_stage,outcome FROM applications WHERE job_id=?",
                                (job_id,),
                            ).fetchone()
                        )
                    ),
                ),
            )

    def applications(self, status: Status | None = None) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT a.*,j.data FROM applications a JOIN jobs j ON a.job_id=j.id ORDER BY a.rowid DESC"
            ).fetchall()
            receipts_by_job: dict[str, list[dict]] = defaultdict(list)
            for row in db.execute("SELECT * FROM submission_receipts ORDER BY id"):
                receipts_by_job[row["job_id"]].append(dict(row))
        applied_statuses = {"applied", "interviewing", "offer", "rejected"}
        result = []
        for row in rows:
            if status is not None and row["status"] != status:
                continue
            data = json.loads(row["data"])
            if str(data.get("source", "")).startswith("freehire:"):
                if url := listing_url(data.get("source_url")):
                    data["source_url"] = url
            item = {**dict(row), "data": data}
            item["receipts"] = receipts_by_job.get(row["job_id"], [])
            item["evidence"] = (
                "receipt"
                if item["receipts"]
                else "self-reported"
                if item["status"] in applied_statuses
                else "none"
            )
            result.append(item)
        return result

    def add_receipt(self, receipt: SubmissionReceipt) -> SubmissionReceipt:
        """Store one receipt and journal the evidence without fetching it."""
        self.job(receipt.job_id)
        if receipt.package_version is not None:
            self.package(receipt.job_id, receipt.package_version)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM events WHERE CASE WHEN json_valid(details) THEN "
                "json_extract(details,'$.confirmation_sha256')=? END LIMIT 1",
                (receipt.sha256,),
            ).fetchone():
                raise ValueError(
                    "A browser acknowledgement is not a receipt. Supply separate employer confirmation"
                )
            try:
                cursor = db.execute(
                    "INSERT INTO submission_receipts(job_id,package_version,channel,kind,value,sha256,observed_at,note,created) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        receipt.job_id,
                        receipt.package_version,
                        receipt.channel,
                        receipt.kind,
                        receipt.value,
                        receipt.sha256,
                        receipt.observed_at,
                        receipt.note,
                        now(),
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("This receipt is already recorded for the job") from exc
            receipt_id = cursor.lastrowid
            db.execute(
                "UPDATE applications SET status='applied', applied_at=COALESCE(applied_at,?) "
                "WHERE job_id=? AND status IN ('discovered','shortlisted','drafting','ready')",
                (now(), receipt.job_id),
            )
            db.execute(
                "INSERT INTO events(job_id,at,status,note,details) "
                "SELECT job_id,?,status,?,? FROM applications WHERE job_id=?",
                (
                    now(),
                    f"Receipt recorded: {receipt.kind} via {receipt.channel}",
                    json.dumps(
                        {"receipt_id": receipt_id, "kind": receipt.kind, "channel": receipt.channel}
                    ),
                    receipt.job_id,
                ),
            )
        return receipt.model_copy(update={"id": receipt_id})

    def receipts(self, job_id: str) -> list[dict]:
        self.job(job_id)
        with self.connect() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM submission_receipts WHERE job_id=? ORDER BY id", (job_id,)
                )
            ]

    def remove_receipt(self, receipt_id: int) -> dict:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT job_id,kind,channel FROM submission_receipts WHERE id=?", (receipt_id,)
            ).fetchone()
            if not row:
                raise ValueError(f"Unknown receipt: {receipt_id}")
            db.execute("DELETE FROM submission_receipts WHERE id=?", (receipt_id,))
            db.execute(
                "INSERT INTO events(job_id,at,status,note,details) "
                "SELECT job_id,?,status,?,? FROM applications WHERE job_id=?",
                (
                    now(),
                    f"Receipt removed: {row['kind']} via {row['channel']}",
                    json.dumps({"receipt_id": receipt_id, "removed": True}),
                    row["job_id"],
                ),
            )
        return {"removed": receipt_id, "job_id": row["job_id"]}

    def history(self, job_id: str) -> list[dict]:
        self.job(job_id)
        with self.connect() as db:
            return [
                dict(r)
                for r in db.execute("SELECT * FROM events WHERE job_id=? ORDER BY id", (job_id,))
            ]

    def save_evaluation(self, job_id: str, evaluation: dict):
        with self.connect() as db:
            db.execute(
                "INSERT INTO evaluations(job_id,data,created) VALUES (?,?,?)",
                (job_id, json.dumps(evaluation), now()),
            )

    def save_assessment(self, job_id: str, assessment: dict) -> dict:
        """Save a typed assessment contract for one job.

        The envelope binds the deterministic result to SHA-256 digests of the
        exact profile and posting inputs plus the contract itself, so replay is
        verifiable and staleness is explicit. This is a recorded score with its
        inputs, never a hiring-probability claim or an external verification.
        """
        self.job(job_id)
        profile_view = self.profile().model_dump(exclude={"revision", "import_warnings"})
        job_view = self.job(job_id).model_dump()
        envelope = {
            "assessment": assessment,
            "algorithm": assessment.get("algorithm"),
            "score": assessment.get("score"),
            "completeness": (assessment.get("assessment") or {}).get("completeness"),
            "contract_sha256": _canonical_digest(assessment),
            "profile_sha256": _canonical_digest(profile_view),
            "job_sha256": _canonical_digest(job_view),
            "weights_sha256": _canonical_digest(assessment.get("weights") or {}),
            "created": now(),
        }
        with self.connect() as db:
            db.execute(
                "INSERT INTO evaluations(job_id,data,created) VALUES (?,?,?)",
                (job_id, json.dumps(envelope), now()),
            )
        return envelope

    def assessment(self, job_id: str) -> dict:
        """The latest saved assessment contract, or legacy rows are reported."""
        self.job(job_id)
        with self.connect() as db:
            rows = [
                json.loads(row["data"])
                for row in db.execute(
                    "SELECT data FROM evaluations WHERE job_id=? ORDER BY id DESC", (job_id,)
                )
            ]
        for row in rows:
            if isinstance(row, dict) and "contract_sha256" in row:
                return row
        raise ValueError("No saved assessment contract for this job; save one first")

    def verify_assessment(self, job_id: str) -> dict:
        """Replay the latest contract against current inputs; never infer equivalence.

        Verified requires an intact contract digest, unchanged job and profile
        digests, and byte-equal recomputation under the recorded algorithm.
        Anything else returns an explicit stale/tampered state.
        """
        from careerkit.matching import evaluate

        self.job(job_id)
        try:
            contract = self.assessment(job_id)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
        assessment = contract["assessment"]
        if _canonical_digest(assessment) != contract.get("contract_sha256"):
            return {
                "status": "contract tampered",
                "verified": False,
                "created": contract["created"],
            }
        profile_view = self.profile().model_dump(exclude={"revision", "import_warnings"})
        job_view = self.job(job_id).model_dump()
        if _canonical_digest(profile_view) != contract.get("profile_sha256"):
            return {
                "status": "profile changed; save a new assessment",
                "verified": False,
                "created": contract["created"],
            }
        if _canonical_digest(job_view) != contract.get("job_sha256"):
            return {
                "status": "posting changed; save a new assessment",
                "verified": False,
                "created": contract["created"],
            }
        replayed = evaluate(self.profile(), self.job(job_id))
        status = "verified" if replayed == assessment else "replay drift; save a new assessment"
        return {
            "status": status,
            "verified": status == "verified",
            "algorithm": contract.get("algorithm"),
            "score": contract.get("score"),
            "completeness": contract.get("completeness"),
            "created": contract["created"],
        }

    @staticmethod
    def _record_package_event(db, job_id: str, stage: Status, note: str, details: dict):
        # Editing documents after submission must preserve the real hiring stage.
        db.execute(
            "UPDATE applications SET status=? WHERE job_id=? "
            "AND status IN ('discovered','shortlisted','drafting','ready')",
            (stage, job_id),
        )
        db.execute(
            "INSERT INTO events(job_id,at,status,note,details) "
            "SELECT job_id,?,status,?,? FROM applications WHERE job_id=?",
            (now(), note, json.dumps(details), job_id),
        )

    def save_package(self, job_id: str, package: dict) -> dict:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute(
                "SELECT COALESCE(MAX(version),0)+1 FROM packages WHERE job_id=?", (job_id,)
            ).fetchone()[0]
            package = {**package, "version": version}
            db.execute(
                "INSERT INTO packages VALUES (?,?,?,?)",
                (job_id, version, json.dumps(package), now()),
            )
            self._record_package_event(
                db,
                job_id,
                Status.drafting,
                f"Draft version {version}",
                {"package_version": version},
            )
        return package

    def package(self, job_id: str, version: int | None = None) -> dict:
        with self.connect() as db:
            if version is None:
                row = db.execute(
                    "SELECT data FROM packages WHERE job_id=? ORDER BY version DESC LIMIT 1",
                    (job_id,),
                ).fetchone()
            else:
                row = db.execute(
                    "SELECT data FROM packages WHERE job_id=? AND version=?", (job_id, version)
                ).fetchone()
        if not row:
            raise ValueError("No application draft for this job/version")
        return json.loads(row[0])

    def save_review(self, job_id: str, version: int, review: dict):
        with self.connect() as db:
            db.execute(
                "INSERT INTO reviews(job_id,version,data,created) VALUES (?,?,?,?)",
                (job_id, version, json.dumps(review), now()),
            )

    def approve_package(self, job_id: str, version: int, package_sha256: str, note: str) -> dict:
        """Insert human approval and mark ready only if the displayed version is latest.

        Comparing and inserting in one write transaction prevents a draft created
        between display and confirmation from being approved unseen.
        """
        from careerkit.applications import digest

        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT data FROM packages WHERE job_id=? ORDER BY version DESC LIMIT 1",
                (job_id,),
            ).fetchone()
            if not row:
                raise ValueError("No application draft for this job/version")
            latest = json.loads(row[0])
            if latest.get("version") != version:
                raise ValueError("A newer draft exists; review the current version before approval")
            if digest(latest) != package_sha256:
                raise ValueError("Displayed package changed; review the current version again")
            reviews = [
                json.loads(r[0])
                for r in db.execute(
                    "SELECT data FROM reviews WHERE job_id=? AND version=?", (job_id, version)
                )
            ]
            if not any(
                r.get("kind") == "deterministic"
                and r.get("passed")
                and r.get("package_sha256") == package_sha256
                for r in reviews
            ):
                raise ValueError("Run applications review as a separate stage before approval")
            result = {
                "kind": "human",
                "passed": True,
                "package_sha256": package_sha256,
                "at": now(),
                "note": note,
            }
            db.execute(
                "INSERT INTO reviews(job_id,version,data,created) VALUES (?,?,?,?)",
                (job_id, version, json.dumps(result), now()),
            )
            self._record_package_event(
                db,
                job_id,
                Status.ready,
                f"Approved version {version}",
                {"package_version": version, "package_sha256": package_sha256},
            )
        return result

    def reviews(self, job_id: str, version: int) -> list[dict]:
        with self.connect() as db:
            return [
                json.loads(r[0])
                for r in db.execute(
                    "SELECT data FROM reviews WHERE job_id=? AND version=? ORDER BY id",
                    (job_id, version),
                )
            ]

    def backup(self, destination: Path):
        destination = destination.absolute()
        validate_storage_root(destination.parent)
        if destination.exists() or destination.is_symlink():
            raise ValueError("Backup destination already exists; choose a new file")
        private_dir(destination.parent)
        archive = Path(str(destination) + ".artifacts")
        sources = [self.root / "applications", self.root / "interviews"]
        if any(destination.is_relative_to(source) for source in sources):
            raise ValueError("Choose a backup destination outside the artifact directories")
        # Reserve the pair before writing either output. The database becomes
        # visible only after every companion artifact has been copied.
        try:
            archive.mkdir(mode=0o700)
        except FileExistsError:
            raise ValueError(
                "Artifact archive destination already exists; choose a new file"
            ) from None
        keep_archive = False
        try:
            files = {}
            for source in sources:
                if source.is_symlink():
                    raise ValueError("Refusing symlinks in backup artifacts")
                for path in sorted(source.rglob("*")):
                    if path.is_symlink():
                        raise ValueError("Refusing symlinks in backup artifacts")
                    if path.is_dir():
                        continue
                    info = path.stat()
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                        raise ValueError("Backup artifacts must be regular files")
                    relative = path.relative_to(self.root).as_posix()
                    archived = archive / relative
                    private_dir(archived.parent)
                    shutil.copyfile(path, archived, follow_symlinks=False)
                    if archived.is_symlink():
                        raise ValueError("Artifact changed during backup")
                    os.chmod(archived, 0o600)
                    with archived.open("rb") as stream:
                        files[relative] = hashlib.file_digest(stream, "sha256").hexdigest()
            write_private(
                archive / "manifest.json", json.dumps({"schema_version": 2, "files": files})
            )
            with tempfile.TemporaryDirectory(
                prefix=".careerkit-backup-", dir=destination.parent
            ) as work:
                temporary = Path(work) / "backup.sqlite3"
                with closing(sqlite3.connect(temporary)) as target, self.connect() as db:
                    db.backup(target)
                os.chmod(temporary, 0o600)
                publish_new(temporary, destination)
                keep_archive = bool(files)
        finally:
            if not keep_archive:
                shutil.rmtree(archive)


def publish_new(temporary: Path, destination: Path) -> None:
    """Publish without overwriting any concurrently created destination."""
    try:
        os.link(temporary, destination)
    except FileExistsError:
        raise ValueError("Destination already exists; choose a new file") from None


_BASE_SCHEMA = {
    "profiles": {"revision", "data", "created"},
    "jobs": {"id", "fingerprint", "data"},
    "applications": {
        "job_id",
        "status",
        "applied_at",
        "follow_up",
        "interview_stage",
        "outcome",
    },
    "events": {"id", "job_id", "at", "status", "note"},
    "evaluations": {"id", "job_id", "data", "created"},
    "packages": {"job_id", "version", "data", "created"},
    "reviews": {"id", "job_id", "version", "data", "created"},
}


def _schema_for(version: int) -> dict[str, set[str]]:
    schema = {table: set(columns) for table, columns in _BASE_SCHEMA.items()}
    if version >= 2:
        schema["events"].add("details")
    if version >= 3:
        schema["job_revisions"] = {"job_id", "version", "data", "at", "reason"}
    if version >= 4:
        schema["submission_receipts"] = {
            "id",
            "job_id",
            "package_version",
            "channel",
            "kind",
            "value",
            "sha256",
            "observed_at",
            "note",
            "created",
        }
    if version >= 5:
        schema["watched_boards"] = {"provider", "board", "reason", "source", "checked"}
        schema["watched_postings"] = {
            "provider",
            "board",
            "url",
            "digest",
            "data",
            "run",
            "change",
            "last_seen",
        }
    return schema


def _validate_backup(db: sqlite3.Connection, version: int) -> None:
    if db.execute("PRAGMA user_version").fetchone()[0] != version:
        raise ValueError("Backup schema version does not match its records")
    schema = _schema_for(version)
    tables = {
        row[0]
        for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    if tables != set(schema):
        raise ValueError("Not a compatible CareerKit backup")
    for table, columns in schema.items():
        actual = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
        if actual != columns:
            raise ValueError("Not a compatible CareerKit backup")
    if db.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger','view')").fetchone():
        raise ValueError("Backup contains unsupported executable schema objects")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Backup contains broken references")

    for revision, data in db.execute("SELECT revision,data FROM profiles"):
        if Profile.model_validate_json(data).revision != revision:
            raise ValueError("Backup profile revision does not match its record")
    job_ids = set()
    for job_id, data in db.execute("SELECT id,data FROM jobs"):
        if Job.model_validate_json(data).id != job_id:
            raise ValueError("Backup job ID does not match its record")
        job_ids.add(job_id)
    for row in db.execute("SELECT status FROM applications"):
        Status(row[0])
    package_keys = set()
    for job_id, package_version, data in db.execute("SELECT job_id,version,data FROM packages"):
        json.loads(data)
        package_keys.add((job_id, package_version))
    for data in db.execute("SELECT data FROM evaluations"):
        json.loads(data[0])
    for data in db.execute("SELECT data FROM reviews"):
        json.loads(data[0])
    if version >= 3:
        for job_id, revision, data in db.execute("SELECT job_id,version,data FROM job_revisions"):
            job = Job.model_validate_json(data)
            if job.id != job_id or revision < 1:
                raise ValueError("Backup job revision does not match its record")
    if version >= 4:
        seen = set()
        columns = (
            "id",
            "job_id",
            "package_version",
            "channel",
            "kind",
            "value",
            "sha256",
            "observed_at",
            "note",
        )
        for row in db.execute(f"SELECT {','.join(columns)} FROM submission_receipts"):
            receipt = SubmissionReceipt.model_validate(dict(zip(columns, row, strict=True)))
            if receipt.job_id not in job_ids:
                raise ValueError("Backup receipt references an unknown job")
            if (
                receipt.package_version is not None
                and (
                    receipt.job_id,
                    receipt.package_version,
                )
                not in package_keys
            ):
                raise ValueError("Backup receipt references an unknown package")
            key = (receipt.job_id, receipt.sha256)
            if key in seen:
                raise ValueError("Backup contains duplicate receipt evidence")
            seen.add(key)


def restore_backup(source: Path, root: Path | None = None) -> Path:
    selected = validate_storage_root(root)
    target = selected / "careerkit.sqlite3"
    if target.exists() or target.is_symlink():
        raise ValueError("Restore requires a fresh storage directory; set CAREERKIT_HOME")
    check_database_path(target)
    if any(Path(str(target) + suffix).exists() for suffix in ("-journal", "-wal", "-shm")):
        raise ValueError("Restore requires a fresh storage directory without database sidecars")
    source = source.absolute()
    if source.is_symlink() or not source.is_file() or source.stat().st_size > 100 * 1024 * 1024:
        raise ValueError("Choose a regular backup under 100 MiB")
    artifact_archive = Path(str(source) + ".artifacts")
    if artifact_archive.is_symlink() or (
        artifact_archive.exists() and not artifact_archive.is_dir()
    ):
        raise ValueError("Artifact archive must be a regular directory")
    if selected.exists() and any(selected.iterdir()):
        raise ValueError("Restore requires an empty storage directory")
    private_dir(selected.parent)
    with tempfile.TemporaryDirectory(prefix=".careerkit-restore-", dir=selected.parent) as work:
        stage = private_dir(Path(work) / "state")
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
            if original.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Invalid backup")
            backup_version = original.execute("PRAGMA user_version").fetchone()[0]
            if backup_version not in range(1, SCHEMA_VERSION + 1):
                raise ValueError("Unsupported backup schema")
            _validate_backup(original, backup_version)
            with closing(sqlite3.connect(stage / "careerkit.sqlite3")) as copy:
                original.backup(copy)
                _migrate(copy, backup_version)
                _validate_backup(copy, SCHEMA_VERSION)
                copy.commit()
        if artifact_archive.is_dir():
            _restore_artifacts(artifact_archive, stage)
        Store(stage)
        # Publish the validated database and its checked files as a unit.
        if selected.exists():
            selected.rmdir()  # Refuses to replace a concurrently populated target.
        stage.rename(selected)
    return selected


def _restore_artifacts(archive: Path, root: Path) -> None:
    manifest_path = archive / "manifest.json"
    if (
        manifest_path.is_symlink()
        or not manifest_path.is_file()
        or manifest_path.stat().st_nlink != 1
    ):
        raise ValueError("Artifact archive needs a regular manifest.json")
    if manifest_path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("Artifact archive manifest exceeds 16 MiB")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected = manifest.get("files") if isinstance(manifest, dict) else None
    if not isinstance(expected, dict):
        raise ValueError("Invalid artifact manifest")

    # Build paths from the actual directory, never from untrusted manifest keys.
    # Reject links and special files even when omitted from the manifest.
    files = {}
    for path in archive.rglob("*"):
        if path.is_symlink():
            raise ValueError("Artifact archive contains a symlink")
        if path == manifest_path or path.is_dir():
            continue
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Artifact archive must contain only regular files")
        files[path.relative_to(archive).as_posix()] = path
    if expected.keys() != files.keys():
        raise ValueError("Artifact archive file list does not match its manifest")
    version = manifest.get("schema_version", 1)
    if version not in (1, 2):
        raise ValueError("Unsupported artifact archive version")
    destination = private_dir(root / "applications") if version == 1 else root
    for relative, source in files.items():
        if version == 2 and Path(relative).parts[0] not in {"applications", "interviews"}:
            raise ValueError("Invalid artifact archive directory")
        target = destination / relative
        private_dir(target.parent)
        shutil.copyfile(source, target, follow_symlinks=False)
        if target.is_symlink():
            raise ValueError("Artifact archive changed during restore")
        os.chmod(target, 0o600)
        with target.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected[relative]:
                raise ValueError(f"Artifact {relative} does not match its recorded hash")


def delete_data(root: Path | None = None) -> None:
    selected = validate_storage_root(root)
    path = selected / "careerkit.sqlite3"
    check_database_path(path)
    if not path.is_file():
        raise ValueError("Not an initialized CareerKit data directory")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
            raise ValueError("Not a supported CareerKit database")
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if (
            not {"profiles", "jobs", "applications", "events", "evaluations", "packages", "reviews"}
            <= tables
        ):
            raise ValueError("Not a CareerKit database")
    for name in (
        "careerkit.sqlite3",
        "careerkit.sqlite3-journal",
        "careerkit.sqlite3-wal",
        "careerkit.sqlite3-shm",
        "report.html",
        "applications",
        "interviews",
        "batches",
        "browser-discovery",
    ):
        item = selected / name
        if item.is_symlink():
            item.unlink()
        elif item.is_dir():
            shutil.rmtree(item)
        elif item.exists():
            item.unlink()
