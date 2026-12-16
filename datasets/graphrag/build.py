"""Builds the example dataset of the GraphRAG guide (docs/guides/graphrag.md).

The data is fictional: the service catalogue of a web shop, with the runbooks, design notes and
postmortems written about its services. The text of every chunk and question is embedded with
sentence-transformers/all-MiniLM-L6-v2 (384 dimensions).

    uv run --with fastembed --with duckdb python build.py <output directory>
"""

import sys

import duckdb
from fastembed import TextEmbedding

MODEL = "sentence-transformers/all-MiniLM-L6-v2"

SERVICES = [
    (1, "storefront-web", "Renders the web shop and the checkout pages."),
    (2, "checkout-api", "Turns a shopping cart into an order and starts the payment."),
    (3, "payment-gateway", "Authorises and captures card payments with the acquiring bank."),
    (4, "ledger-db", "PostgreSQL cluster that records every money movement as double-entry rows."),
    (5, "fraud-scoring", "Scores every payment attempt for fraud risk."),
    (6, "feature-store", "Serves precomputed customer features to the fraud model."),
    (7, "invoice-service", "Builds PDF invoices from ledger entries."),
    (8, "notification-service", "Sends e-mail and push messages."),
    (9, "reporting-warehouse", "Nightly analytical copy of the ledger for finance reports."),
    (10, "auth-service", "Issues and validates login sessions and API tokens."),
    (11, "refund-worker", "Background job that executes refunds through the payment gateway."),
]

TEAMS = [
    (1, "Storefront"),
    (2, "Payments"),
    (3, "Risk"),
    (4, "Finance Engineering"),
    (5, "Platform"),
]

# (service, the service it depends on)
DEPENDS_ON = [
    ("storefront-web", "checkout-api"),
    ("storefront-web", "auth-service"),
    ("checkout-api", "payment-gateway"),
    ("checkout-api", "auth-service"),
    ("payment-gateway", "ledger-db"),
    ("payment-gateway", "fraud-scoring"),
    ("fraud-scoring", "feature-store"),
    ("invoice-service", "ledger-db"),
    ("notification-service", "invoice-service"),
    ("reporting-warehouse", "ledger-db"),
    ("refund-worker", "payment-gateway"),
]

# (team, service)
OWNS = [
    ("Storefront", "storefront-web"),
    ("Storefront", "checkout-api"),
    ("Payments", "payment-gateway"),
    ("Payments", "ledger-db"),
    ("Payments", "refund-worker"),
    ("Risk", "fraud-scoring"),
    ("Risk", "feature-store"),
    ("Finance Engineering", "invoice-service"),
    ("Finance Engineering", "reporting-warehouse"),
    ("Platform", "auth-service"),
    ("Platform", "notification-service"),
]

# (source document, text, services the text mentions)
CHUNKS = [
    (
        "runbook/ledger-db",
        "ledger-db is the PostgreSQL cluster that records every money movement as double-entry "
        "bookkeeping rows. A failover to the standby takes about four minutes, and writes are "
        "rejected until it completes.",
        ["ledger-db"],
    ),
    (
        "postmortem/2024-03-12",
        "On 12 March the primary of ledger-db ran out of disk because WAL archiving had stalled "
        "for two days. Writes failed for 47 minutes until the archive backlog was cleared.",
        ["ledger-db"],
    ),
    (
        "design/payment-gateway",
        "payment-gateway authorises and captures card payments with the acquiring bank. Each "
        "capture is written to ledger-db in the same request, so a capture fails when the ledger "
        "rejects writes.",
        ["payment-gateway", "ledger-db"],
    ),
    (
        "design/checkout-api",
        "checkout-api turns a cart into an order and calls payment-gateway synchronously. When the "
        "payment call fails, the order stays in the state pending_payment and the customer sees "
        "an error page.",
        ["checkout-api", "payment-gateway"],
    ),
    (
        "design/storefront-web",
        "storefront-web renders the shop and the Pay button. It sends the cart to checkout-api and "
        "shows the order confirmation that comes back.",
        ["storefront-web", "checkout-api"],
    ),
    (
        "design/invoice-service",
        "invoice-service builds a PDF invoice for every captured payment by reading the entries "
        "of that order from ledger-db.",
        ["invoice-service", "ledger-db"],
    ),
    (
        "design/notification-service",
        "notification-service sends e-mail and push messages. The order confirmation e-mail "
        "attaches the invoice PDF, which it fetches from invoice-service.",
        ["notification-service", "invoice-service"],
    ),
    (
        "runbook/reporting-warehouse",
        "reporting-warehouse is rebuilt every night at 02:00 from a snapshot of ledger-db. Finance "
        "uses it for the monthly revenue report.",
        ["reporting-warehouse", "ledger-db"],
    ),
    (
        "design/fraud-scoring",
        "fraud-scoring returns a risk score between 0 and 1 for each payment attempt. "
        "payment-gateway declines attempts that score above 0.9.",
        ["fraud-scoring", "payment-gateway"],
    ),
    (
        "design/feature-store",
        "feature-store serves precomputed customer features, such as the number of orders in the "
        "last 30 days, to fraud-scoring with a latency budget of 20 ms.",
        ["feature-store", "fraud-scoring"],
    ),
    (
        "runbook/refund-worker",
        "refund-worker is a background job that executes approved refunds through payment-gateway. "
        "It retries a failed refund every 15 minutes for up to 24 hours.",
        ["refund-worker", "payment-gateway"],
    ),
    (
        "runbook/auth-service",
        "auth-service issues login sessions and API tokens. Its signing certificate has to be "
        "rotated every 90 days; an expired certificate makes every token validation fail.",
        ["auth-service"],
    ),
    (
        "postmortem/2024-06-02",
        "On 2 June customers could not log in for 25 minutes because the signing certificate of "
        "auth-service had expired. The rotation reminder had gone to a mailbox nobody reads.",
        ["auth-service"],
    ),
    (
        "postmortem/2024-09-18",
        "On 18 September the nightly rebuild of reporting-warehouse failed because the TLS "
        "certificate of its object storage endpoint had expired.",
        ["reporting-warehouse"],
    ),
    (
        "postmortem/2024-10-30",
        "On 30 October feature-store answered slowly after a cache node was replaced, and "
        "fraud-scoring timed out on one request in five.",
        ["feature-store", "fraud-scoring"],
    ),
    (
        "handbook/on-call",
        "Payments on-call is paged for any alert on payment-gateway or ledger-db. Risk on-call "
        "covers fraud-scoring during office hours only.",
        ["payment-gateway", "ledger-db", "fraud-scoring"],
    ),
]

QUESTIONS = [
    (1, "What stops working when the ledger database is down?"),
    (2, "Have we had outages caused by an expired certificate?"),
]


def main(out_dir: str) -> None:
    model = TextEmbedding(MODEL)

    def embed(texts):
        return [[float(x) for x in v] for v in model.embed(texts)]

    service_id = {name: sid for sid, name, _ in SERVICES}
    team_id = {name: tid for tid, name in TEAMS}

    con = duckdb.connect()
    con.execute("CREATE TABLE service (id INTEGER, name VARCHAR, description VARCHAR)")
    con.executemany("INSERT INTO service VALUES (?, ?, ?)", SERVICES)
    con.execute("CREATE TABLE team (id INTEGER, name VARCHAR)")
    con.executemany("INSERT INTO team VALUES (?, ?)", TEAMS)
    con.execute("CREATE TABLE depends_on (service_id INTEGER, dependency_id INTEGER)")
    con.executemany(
        "INSERT INTO depends_on VALUES (?, ?)",
        [(service_id[s], service_id[d]) for s, d in DEPENDS_ON],
    )
    con.execute("CREATE TABLE owns (team_id INTEGER, service_id INTEGER)")
    con.executemany(
        "INSERT INTO owns VALUES (?, ?)", [(team_id[t], service_id[s]) for t, s in OWNS]
    )

    con.execute("CREATE TABLE chunk (id INTEGER, source VARCHAR, text VARCHAR, embedding FLOAT[384])")
    chunk_vectors = embed([text for _, text, _ in CHUNKS])
    con.executemany(
        "INSERT INTO chunk VALUES (?, ?, ?, ?)",
        [(i + 1, src, text, vec) for i, ((src, text, _), vec) in enumerate(zip(CHUNKS, chunk_vectors))],
    )
    con.execute("CREATE TABLE mentions (chunk_id INTEGER, service_id INTEGER)")
    con.executemany(
        "INSERT INTO mentions VALUES (?, ?)",
        [(i + 1, service_id[s]) for i, (_, _, names) in enumerate(CHUNKS) for s in names],
    )

    con.execute("CREATE TABLE question (id INTEGER, text VARCHAR, embedding FLOAT[384])")
    question_vectors = embed([text for _, text in QUESTIONS])
    con.executemany(
        "INSERT INTO question VALUES (?, ?, ?)",
        [(qid, text, vec) for (qid, text), vec in zip(QUESTIONS, question_vectors)],
    )

    for table in ("service", "team", "depends_on", "owns", "chunk", "mentions", "question"):
        con.execute(f"COPY (FROM {table} ORDER BY ALL) TO '{out_dir}/{table}.parquet' (FORMAT parquet)")
        print(table, con.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
    print("duckdb", duckdb.__version__, "model", MODEL)


if __name__ == "__main__":
    main(sys.argv[1])
