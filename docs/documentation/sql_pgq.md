# SQL/PGQ

SQL/PGQ is a graph query language built on top of SQL, designed to bring graph pattern matching capabilities to both seasoned SQL users and those new to graph technology. Standardized by the International Organization for Standardization (ISO), it offers a declarative approach to querying property graphs, which store nodes, edges, and properties.

The language features a visual graph syntax inspired by Cypher while also supporting traditional SQL syntax, easing the transition for SQL users. With SQL/PGQ, you can query property graphs to:

- Discover paths between nodes
- Identify specific graph patterns
- Calculate the shortest path between two nodes

See [here](https://github.com/szarnyasg/gql-sql-pgq-pointers) for a list of resources related to SQL/PGQ.

## Loading DuckPGQ

Load the extension and activate the SQL/PGQ syntax on your connection. The `SET` statement has to run on every connection, before any query that uses SQL/PGQ syntax. See [Loading DuckPGQ](loading.md) for details.

```sql
INSTALL duckpgq FROM community;
LOAD duckpgq;
SET active_grammar_extensions = ['duckpgq'];
```

## Loading data
Starting with an empty DuckDB database, load the `Person` and `Person_knows_person` tables from the LDBC SNB dataset using the following commands:
```sql
CREATE TABLE Person AS SELECT * FROM 'https://gist.githubusercontent.com/Dtenwolde/2b02aebbed3c9638a06fda8ee0088a36/raw/8c4dc551f7344b12eaff2d1438c9da08649d00ec/person-sf0.003.csv';
CREATE TABLE Person_knows_person AS SELECT * FROM 'https://gist.githubusercontent.com/Dtenwolde/81c32c9002d4059c2c3073dbca155275/raw/8b440e810a48dcaa08c07086e493ec0e2ec6b3cb/person_knows_person-sf0.003.csv';
```

## Creating the property graph

Next, create a property graph, which is persistent across database sessions and automatically reflects changes made to the underlying data. Similar to a `VIEW`, the property graph provides a layer for querying graph structures, ensuring that updates to the base tables are immediately reflected in the graph representation. For more details, refer to [Property graph](property_graph.md).

Use the following command to define the property graph:

```sql
CREATE PROPERTY GRAPH snb
VERTEX TABLES (
    Person
  )
EDGE TABLES (
    Person_knows_person
        SOURCE KEY ( person1id ) REFERENCES Person ( id )
        DESTINATION KEY ( person2id ) REFERENCES Person ( id )
        LABEL Knows
  );
```

If successful, you will see the following confirmation, allowing you to execute queries using SQL/PGQ syntax on the created property graph:
```sql { .yaml .no-copy }
┌─────────┐
│ Success │
│ boolean │
├─────────┤
│ 0 rows  │
└─────────┘
```

## Pattern matching queries

SQL/PGQ uses a visual graph syntax, inspired by Cypher. Vertex elements are denoted by `()` and edge elements are denoted by `[]`. Here is an example of a pattern-matching query where we find friends of Jan and return their first names.

```sql
FROM GRAPH_TABLE (snb
  MATCH (a:Person WHERE a.firstName = 'Jan')-[k:Knows]->(b:Person)
  COLUMNS (b.firstName)
);
```

The result will be:

```sql { .yaml .no-copy }
┌───────────┐
│ firstName │
│  varchar  │
├───────────┤
│ Ali       │
│ Otto      │
│ Bryn      │
│ Hans      │
└───────────┘
```

Thanks to DuckDB’s friendlier syntax ([blog post 1](https://duckdb.org/2022/05/04/friendlier-sql.html), [blog post 2](https://duckdb.org/2023/08/23/even-friendlier-sql.html)) we can omit the `SELECT` and instead use the `COLUMNS` clause.

A `GRAPH_TABLE` can be used anywhere DuckDB accepts a table: in joins, subqueries, CTEs, `CREATE TABLE AS`, `INSERT INTO ... SELECT`, and `COPY`. The keyword can also be written as two words, `GRAPH TABLE`.

[Pattern Matching](pattern_matching.md) describes the parts of a pattern in detail: element syntax, vertices without a label, edge directions, filters, predicates on elements, the `COLUMNS` clause and optional edges.

## Path-finding

SQL/PGQ also has a concise syntax for finding paths, such as the shortest path between two vertices. See [Path-Finding](path_finding.md).

## Views and prepared statements

- `GRAPH_TABLE` queries can be prepared, with SQL `PREPARE` or through the prepared statements of a client API, and can take parameters such as `(a:Person WHERE a.id = $1)`.
- `CREATE PROPERTY GRAPH` and the other property graph statements cannot be prepared with SQL `PREPARE` (`Parser Error: EXTENSION_STATEMENT is not a preparable statement`), but they can through the prepared statements of a client API.
- A prepared `ALTER PROPERTY GRAPH` is checked when it is prepared and applied to the graph as it is each time it is executed, so changes made to the graph in between are kept. When the graph has changed so that the alteration no longer applies, the execution fails with the error the statement would give unprepared: for example `Binder Error: Property graph g does not exist` after the graph was dropped, or `Binder Error: edge table "k" is not part of property graph g` when a prepared `DROP EDGE TABLES (k)` runs a second time.
- A `GRAPH_TABLE` query can also be run through DuckDB's `query()` table function, for example `FROM query('FROM GRAPH_TABLE (school MATCH (a:Student) COLUMNS (a.name))')`.
- Views over a `GRAPH_TABLE` can only be created in an in-memory database. In a file-backed database, `CREATE VIEW` fails with `Cannot serialize a table function with process-local bind input`. Queries that read the view also need the grammar to be active.
