"""Load one synthetic evaluation transactionally and publish SQL aggregates."""
import argparse
import csv
from hashlib import sha256
import json
import os
from pathlib import Path

from sqlalchemy import Column, Float, ForeignKey, ForeignKeyConstraint, Integer, MetaData
from sqlalchemy import String, Table, create_engine, insert, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from _bootstrap import ROOT
from app.services.diagnosis import instant
from evaluate_portfolio import evaluate
from portfolio_corpus import corpus, digest

SCHEMA_VERSION = 1
METADATA = MetaData()
BATCHES = Table("portfolio_batches", METADATA,
                Column("batch_id", String(64), primary_key=True),
                Column("schema_version", Integer, nullable=False),
                Column("input_sha256", String(64), nullable=False),
                Column("label_sha256", String(64), nullable=False),
                Column("provenance", String, nullable=False))
INCIDENTS = Table("portfolio_incidents", METADATA,
                  Column("batch_id", ForeignKey(BATCHES.c.batch_id), primary_key=True),
                  Column("incident_id", String, primary_key=True),
                  Column("scenario_group", String, nullable=False),
                  Column("split", String, nullable=False),
                  Column("cutoff_utc", String, nullable=False),
                  Column("family", String, nullable=False),
                  Column("expected_service", String),
                  Column("expected_mechanism", String),
                  Column("freshness", String, nullable=False))


def incident_fk():
    return ForeignKeyConstraint(["batch_id", "incident_id"],
                                [INCIDENTS.c.batch_id, INCIDENTS.c.incident_id])


OBSERVATIONS = Table("portfolio_observations", METADATA,
                     Column("batch_id", String(64), primary_key=True),
                     Column("incident_id", String, primary_key=True),
                     Column("observation_id", String, primary_key=True),
                     Column("service", String, nullable=False),
                     Column("observed_utc", String, nullable=False),
                     Column("source_utc", String),
                     Column("status", String, nullable=False), incident_fk())
PREDICTIONS = Table("portfolio_predictions", METADATA,
                    Column("batch_id", String(64), primary_key=True),
                    Column("incident_id", String, primary_key=True),
                    Column("ranker", String, primary_key=True),
                    Column("ranker_sha256", String(64), nullable=False),
                    Column("case_sha256", String(64), nullable=False),
                    Column("service", String),
                    Column("mechanism", String),
                    Column("decision", String, nullable=False),
                    Column("correct", Integer, nullable=False),
                    Column("citation_correct", Integer),
                    Column("latency_ms", Float), incident_fk())


def facts(evaluation, batch_id):
    inputs, _ = corpus()
    source = {row["id"]: row for row in inputs}
    incidents, observations, predictions = [], [], []
    status_counts = {"input": 0, "malformed": 0}
    for row in evaluation["runs"]["reference"]["cases"]:
        raw = source[row["incident_id"]]["logs"]
        cutoff = instant(row["cutoff"])
        boundary = {ev["id"]: ev for ev in row["evidence"]}
        seen = set()
        case_statuses = []
        for index, log in enumerate(sorted(raw, key=lambda entry: instant(entry["timestamp"]))):
            arrival = instant(log["timestamp"])
            event_time = log.get("event_time")
            event_id = log.get("event_id")
            parts = [row["incident_id"], log["service_id"], log["timestamp"], log["message"]]
            if event_id:
                parts.append(event_id)
            # Match the runtime's evidence ID, including the original timestamp representation.
            key = sha256("\n".join(parts).encode()).hexdigest()[:20]
            identity = (log["service_id"], event_id) if event_id else (key,)
            if arrival > cutoff:
                status = "after_cutoff"
            elif event_time and instant(event_time) > arrival:
                status = "invalid_source_time"
            elif identity in seen:
                status = "duplicate"
            else:
                seen.add(identity)
                status = boundary[key].get("excluded_from_scoring", "eligible")
            case_statuses.append(status)
            status_counts[status] = status_counts.get(status, 0) + 1
            status_counts["input"] += 1
            observations.append(dict(batch_id=batch_id, incident_id=row["incident_id"],
                                     observation_id=f"{key}-{index}", service=log["service_id"],
                                     observed_utc=arrival.isoformat(), source_utc=(
                                         instant(event_time).isoformat() if event_time else None),
                                     status=status))
        expected_service, expected_mechanism = row["expected"] or (None, None)
        freshness = ("stale excluded" if "stale_source_time" in case_statuses else
                     "source time present" if any("event_time" in log for log in raw) else
                     "source time unavailable")
        incidents.append(dict(batch_id=batch_id, incident_id=row["incident_id"],
                              scenario_group=row["group"], split=row["split"],
                              cutoff_utc=cutoff.isoformat(), family=row["family"],
                              expected_service=expected_service, expected_mechanism=expected_mechanism,
                              freshness=freshness))
    for name, run in evaluation["runs"].items():
        for row in run["cases"]:
            service, mechanism = row["prediction"] or (None, None)
            predictions.append(dict(batch_id=batch_id, incident_id=row["incident_id"], ranker=name,
                                    ranker_sha256=evaluation["ranker_sha256"][name],
                                    case_sha256=row["input_sha256"], service=service, mechanism=mechanism,
                                    decision=row["decision"], correct=int(row["correct"]),
                                    citation_correct=(None if row["citation_correct"] is None
                                                      else int(row["citation_correct"])),
                                    latency_ms=row.get("latency_ms")))
    return incidents, observations, predictions, status_counts


def query(connection, filename, batch_id):
    statement = (ROOT / "data/evaluation/sql" / filename).read_text()
    return [dict(row) for row in connection.execute(text(statement), {"batch_id": batch_id}).mappings()]


def publish(url, include_timings=False):
    evaluation = evaluate("all", include_timings)
    lock = evaluation["manifest"]
    batch_id = digest([lock, evaluation["ranker_sha256"], SCHEMA_VERSION, include_timings])
    incidents, observations, predictions, statuses = facts(evaluation, batch_id)
    engine = create_engine(url, hide_parameters=True)
    try:
        if engine.dialect.name not in {"postgresql", "sqlite"}:
            raise ValueError("Use a disposable PostgreSQL or SQLite analytics database")
        METADATA.create_all(engine)
        insert_once = pg_insert if engine.dialect.name == "postgresql" else sqlite_insert
        with engine.begin() as connection:
            inserted = connection.execute(
                insert_once(BATCHES).values(batch_id=batch_id, schema_version=SCHEMA_VERSION,
                                           input_sha256=lock["input_sha256"],
                                           label_sha256=lock["label_sha256"],
                                           provenance=lock["provenance"])
                .on_conflict_do_nothing(index_elements=[BATCHES.c.batch_id])
                .returning(BATCHES.c.batch_id)
            ).scalar_one_or_none()
            if inserted:
                connection.execute(insert(INCIDENTS), incidents)
                connection.execute(insert(OBSERVATIONS), observations)
                connection.execute(insert(PREDICTIONS), predictions)
            dashboard = {
                "manifest": lock, "ranker_sha256": evaluation["ranker_sha256"],
                "batch_id": batch_id, "case_cutoff": incidents[0]["cutoff_utc"],
                "observation_counts": statuses,
                "cells": query(connection, "portfolio_metrics.sql", batch_id),
                "incident_volume": query(connection, "portfolio_volume.sql", batch_id),
                "ranking_latency": query(connection, "portfolio_latency.sql", batch_id),
            }
    finally:
        engine.dispose()
    return dashboard, bool(inserted)


def write_exports(output, dashboard):
    output.mkdir(parents=True, exist_ok=True)
    (output / "portfolio-metrics.json").write_text(json.dumps(dashboard, indent=2) + "\n")
    with (output / "portfolio-metrics.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dashboard["cells"][0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(dashboard["cells"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--timings", action="store_true")
    args = parser.parse_args()
    result, inserted = publish(os.getenv("OPSASSIST_PORTFOLIO_DB", "sqlite://"), args.timings)
    write_exports(args.out, result)
    print(json.dumps({"batch_id": result["batch_id"], "inserted": inserted,
                      "observation_counts": result["observation_counts"]}))
