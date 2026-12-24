# Property Graph

## CREATE

The first step in using SQL/PGQ is creating a property graph as a layer on top of your data. Property graphs are stored in the database, so they persist across sessions when you use a database file, and they are shared between connections. Like a view, a property graph does not copy any data: queries always read the current contents of the underlying tables.

The definitions are kept in a table named `__duckpgq_internal`. DuckPGQ creates it on the first `CREATE PROPERTY GRAPH` or `ALTER PROPERTY GRAPH` in a database, and no other statement writes it: loading DuckPGQ and running queries, `DESCRIBE PROPERTY GRAPH`, `DROP PROPERTY GRAPH IF EXISTS` or [`PRAGMA show_property_graphs`](pragma.md#show_property_graphs) on a database without property graphs leave the database file unchanged. A `CREATE PROPERTY GRAPH` that fails its checks can still leave the empty table behind.

!!! warning "Property graphs over attached databases"
    The definition of a property graph is stored in the database DuckDB was started with, even when you create the graph after `USE`-ing an attached database. A property graph defined on an attached database is therefore not saved in that database file. It is kept as long as the default database is: until the session ends for an in-memory database, or in the default database file otherwise.

The property graph statements on this page require the SQL/PGQ grammar to be active on the connection (see [Loading DuckPGQ](loading.md)):

```sql
SET active_grammar_extensions = ['duckpgq'];
```

The tables will be divided into vertex tables and edge tables, having a primary key-foreign key relationship. An edge table should have a column defining the source node and a column describing the destination node.

To create a property graph the syntax is as follows:

```sql
CREATE [ OR REPLACE ] PROPERTY GRAPH [ IF NOT EXISTS ] <property graph name>
VERTEX TABLES (
	<vertex table>
[, <vertex table> ]
)
[ EDGE TABLES (
	<edge table>
[, <edge table> ] ) ];
```

`OR REPLACE` and `IF NOT EXISTS` cannot be combined. Without either, creating a property graph with a name that already exists results in an error.

At least one `<vertex table>` must be specified to create a valid property graph. The `EDGE TABLES` are optional. For example to make a property graph over a subset of the [Social Network Benchmark dataset](https://ldbcouncil.org/benchmarks/snb/) from LDBC: 

```sql
CREATE PROPERTY GRAPH snb 
VERTEX TABLES (
  Person, 
  Message,
  Forum
) 
EDGE TABLES (
  Person_knows_person     SOURCE KEY (Person1Id) REFERENCES Person (id)
                          DESTINATION KEY (Person2Id) REFERENCES Person (id)
                          LABEL Knows,
  Forum_hasMember_Person  SOURCE KEY (ForumId) REFERENCES Forum (id)
                          DESTINATION KEY (PersonId) REFERENCES Person (id)
                          LABEL hasMember,
  Person_likes_Message    SOURCE KEY (PersonId) REFERENCES Person (id)
                          DESTINATION KEY (id) REFERENCES Message (id)
                          LABEL likes_Message
);
```

### Vertex table

```sql
<table name> [ AS <table name alias> ] [ PROPERTIES (<Properties>) ] [ LABEL <Label> ] 
```

Only the table name is required for the vertex table; the table name alias, [properties](property_graph.md#properties), and [label](property_graph.md#label) are optional. 

### Edge table

To define the edge table, it is necessary to specify the table name, along with the source and destination keys.

In the following example, the source of the edge references the `Person` table, where the primary key is `id` and the foreign key is `personId`. The destination references the `Message` table, where both the primary key and the foreign key are `id`.

```sql
Person_likes_Message  SOURCE KEY (PersonId) REFERENCES Person (id)
                      DESTINATION KEY (id) REFERENCES Message (id)
                      LABEL likes_Message
```

The `LABEL` and the `PROPERTIES` are optional.

### Composite keys

Source and destination keys can consist of multiple columns. List the columns in the same order on both sides of `REFERENCES`:

```sql
CREATE PROPERTY GRAPH travel
VERTEX TABLES (Passenger, Flight)
EDGE TABLES (
  books SOURCE KEY (passenger_id) REFERENCES Passenger (id)
        DESTINATION KEY (carrier, number) REFERENCES Flight (carrier, number)
        LABEL Books
);
```

The key and the columns it references must have the same number of columns. Otherwise the statement fails:

```sql { .yaml .no-copy }
Invalid Error: The DESTINATION KEY of edge table books has 1 column(s) (carrier), but REFERENCES Flight lists 2 column(s) (carrier, number)
```

An edge connects the vertices whose key matches it on all columns, also in path-finding (`->+`, `{n,m}`, `ANY SHORTEST`) and in the [graph functions](graph_functions.md). In the following graph a station is identified by its line and stop:

```sql
CREATE TABLE Station (line VARCHAR, stop INTEGER, name VARCHAR);
INSERT INTO Station VALUES ('A', 1, 'Central'), ('A', 2, 'Harbour'), ('B', 1, 'Museum'), ('B', 2, 'Park');
CREATE TABLE Track (from_line VARCHAR, from_stop INTEGER, to_line VARCHAR, to_stop INTEGER);
INSERT INTO Track VALUES ('A', 1, 'A', 2), ('A', 2, 'B', 2), ('B', 1, 'B', 2);

CREATE PROPERTY GRAPH metro
VERTEX TABLES (Station)
EDGE TABLES (
  Track SOURCE KEY (from_line, from_stop) REFERENCES Station (line, stop)
        DESTINATION KEY (to_line, to_stop) REFERENCES Station (line, stop)
);

FROM GRAPH_TABLE (metro
  MATCH p = ANY SHORTEST (a:Station WHERE a.name = 'Central')-[t:Track]->+(b:Station)
  COLUMNS (b.name, path_length(p) AS hops)
) ORDER BY hops;
```
```sql { .yaml .no-copy }
┌─────────┬───────┐
│  name   │ hops  │
│ varchar │ int64 │
├─────────┼───────┤
│ Harbour │     1 │
│ Park    │     2 │
└─────────┴───────┘
```

An undirected edge, `(a)-[t]-(b)`, follows each track in both directions. The key columns of `t` are those of the stored row, also on a track walked backwards (see [Edge directions](pattern_matching.md#edge-directions)):

```sql
FROM GRAPH_TABLE (metro
  MATCH (a:Station WHERE a.name = 'Park')-[t:Track]-(b:Station)
  COLUMNS (b.name, t.from_line, t.from_stop, t.to_line, t.to_stop)
) ORDER BY name;
```
```sql { .yaml .no-copy }
┌─────────┬───────────┬───────────┬─────────┬─────────┐
│  name   │ from_line │ from_stop │ to_line │ to_stop │
│ varchar │  varchar  │   int32   │ varchar │  int32  │
├─────────┼───────────┼───────────┼─────────┼─────────┤
│ Harbour │ A         │         2 │ B       │       2 │
│ Museum  │ B         │         1 │ B       │       2 │
└─────────┴───────────┴───────────┴─────────┴─────────┘
```

An undirected edge needs a source key and a destination key with the same number of columns. Over `books` in the `travel` graph above, whose source key has one column and destination key two, `(p:Passenger)-[b:Books]-(f:Flight)` fails:

```sql { .yaml .no-copy }
Not implemented Error: Undirected edge pattern over edge table books, whose source key has 1 columns and destination key 2: the keys cannot be swapped
```

Some parts of DuckPGQ still use only the first key column:

- The graph functions name each vertex in their result by the first column of its key, so two vertices can share a name there: `weakly_connected_component('metro', 'Station', 'Track')` returns the rows `A` and `B` twice each.
- `dijkstra`, `bellman_ford` and `k_hop_neighborhood` take their source as a single value and look it up in the first key column; `astar` does the same for its source and target, and its path lists the first key column.

### Edges must reference existing vertices

When creating a property graph, DuckPGQ checks that the source and destination key of every edge row references an existing row in the vertex table. If not, the statement fails and the property graph is not created:

```sql { .yaml .no-copy }
Constraint Error: Incomplete edge: a row of edge table e has destination key (dst) = (99), which references no row in vertex table v (id). Every edge key must reference an existing vertex; fix or remove the row before creating the property graph.
```

This check runs only when the property graph is created. Rows that are inserted or modified afterwards are not checked again. Queries rely on the edges being complete, so keep the edge and vertex tables consistent, for example with foreign key constraints.

### Pre-defined PK-FK relations

If the PK-FK relationships have already been defined during table creation, it is not necessary to repeat them when creating a property graph, unless this leads to ambiguity. The system will automatically infer the relationships based on the existing PK-FK constraints.

**Simple Example**

Given the following schema:

```sql
CREATE TABLE a (
  id BIGINT PRIMARY KEY,
  name VARCHAR
);
CREATE TABLE b (
  id BIGINT PRIMARY KEY,
  description VARCHAR
);
CREATE TABLE edge_ab (
  id BIGINT PRIMARY KEY,
  src BIGINT REFERENCES a(id),
  dst BIGINT REFERENCES b(id)
);
```

The following is sufficient during property graph creation:

```sql
CREATE PROPERTY GRAPH g_relationship
VERTEX TABLES (a, b)
EDGE TABLES (edge_ab SOURCE a DESTINATION b);
```

Here, the system can infer that the column src in edge_ab references the primary key in a, and dst references the primary key in b.

**Handling Ambiguity in PK-FK Relationships**

If an edge table has more than one PK-FK relationship defined with the same vertex table, it becomes ambiguous which relationship to use for the SOURCE and DESTINATION. In this case, you must explicitly define both the source and destination keys.

Consider the following schema:

```sql
CREATE TABLE Person(
	id BIGINT PRIMARY KEY
);

CREATE TABLE Person_knows_Person(
	Person1Id BIGINT REFERENCES Person (id), 
	Person2Id BIGINT REFERENCES Person (id)
);

```

Attempting to create the property graph without explicitly defining the primary and foreign keys will result in an error:

```sql
CREATE PROPERTY GRAPH snb
VERTEX TABLES (Person)
EDGE TABLES (Person_knows_Person SOURCE Person DESTINATION Person);
```

**Error**:

```sql
Invalid Error: Multiple primary key - foreign key relationships detected between Person_knows_Person and Person. Please explicitly define the primary key and foreign key columns using `SOURCE KEY <primary key> REFERENCES Person <foreign key>`
```

**Resolving Ambiguity**

To resolve this, you must explicitly define the primary and foreign key columns for the source and destination relationships, as follows:

```sql
CREATE PROPERTY GRAPH snb
VERTEX TABLES (Person)
EDGE TABLES (Person_knows_Person 
             SOURCE KEY (Person1Id) REFERENCES Person(id) 
             DESTINATION KEY (Person2Id) REFERENCES Person(id));
```

By specifying the KEY and REFERENCES clauses explicitly, you remove any ambiguity, allowing the graph creation to proceed successfully.

### Inheritance

Inheritance in relational databases can be achieved by using a special column that indicates the type of entity, allowing a single table to store multiple types of related entities. This approach is often referred to as single-table inheritance.

Consider a table called `Organisation` that can represent different types of organizations, such as companies and universities. We use a special column called `typemask` to indicate the type of organization.

| id | type | name | typeMask |
| --- | --- | --- | --- |
| 6466 | University | National_Chung_Hsing_University | 2  |
| 812 | Company | Tepavia_Trans | 1 |
| 7677 | University | University_of_Arkansas_Graduate_School | 2 |
| 5103 | University | Villahermosa_Institute_of_Technology | 2 |
| 231 | Company | Kivalliq_Air | 1 |

- **Table Name:** `Organisation`
- **Special Column:** `typemask` - This integer column (`INTEGER` or `BIGINT`) indicates the type of organization as a bitmask: `1` for a company and `2` for a university.
- **Primary Key:** `id` - This uniquely identifies each organization in the table.

In this example, the `Organisation` table can store different types of organizations by using the `typemask` column to distinguish between them. This approach allows for flexibility and avoids the need for multiple tables to represent each type of organization.

#### Inheritance Definition

The inheritance is defined using the `typemask` column:

```sql
Organisation LABEL Organisation IN typemask(company, university)
```

Here, `LABEL Organisation` indicates that the table `Organisation` is being defined. The `IN typemask(company, university)` part specifies that the `typemask` column will be used to indicate whether a record is a `company` or a `university`.

Each sublabel corresponds to one bit of the discriminator column, in the order they are listed: the first sublabel (`company`) matches rows where bit `1` is set, the second (`university`) matches rows where bit `2` is set, the third would match bit `4`, and so on. A row can have multiple sublabels, for example `typemask = 3` matches both `company` and `university`. The label `Organisation` itself matches all rows.

By using this approach, you can efficiently manage different types of related entities within a single table, simplifying your database design and queries.

Within a `MATCH` statement, we can now use the labels `company` or `university` to create a filter on these types: 

```sql
FROM GRAPH_TABLE (snb
  MATCH (a:person)-[w:worksAt]->(c:company)
  COLUMNS (a.firstName, c.name)
)
```

### Properties

Properties can restrict the columns used in a SQL/PGQ query. 

The specifications allow several options: 

- `PROPERTIES (column [, <column>])`: List the columns allowed from the original table
- `PROPERTIES [ARE] ALL COLUMNS [EXCEPT (column [, column])]`: Allow all columns from the original table except the columns listed in the `EXCEPT` list.
- `ALL PROPERTIES`: Allow all columns from the original table. This is the default when no properties are specified.
- `NO PROPERTIES`: Allow no columns from the original table

A property in a `PROPERTIES` list can be given a name of its own with `AS`. Queries then refer to the property by that name, not by the column name, and a selected property is returned under its property name:

```sql
CREATE TABLE University (id BIGINT PRIMARY KEY, name VARCHAR);
INSERT INTO University VALUES (10, 'UvA'), (11, 'VU');

CREATE PROPERTY GRAPH campus
VERTEX TABLES (University PROPERTIES (id, name AS uni_name) LABEL Uni);

FROM GRAPH_TABLE (campus
  MATCH (u:Uni)
  COLUMNS (u.uni_name)
)
ORDER BY uni_name;
```

```sql { .yaml .no-copy }
┌──────────┐
│ uni_name │
│ varchar  │
├──────────┤
│ UvA      │
│ VU       │
└──────────┘
```

Referencing something that is not a property of the element results in an error that lists the properties the element has:

```sql
FROM GRAPH_TABLE (campus MATCH (u:Uni) COLUMNS (u.name));
```

```sql { .yaml .no-copy }
Binder Error: Property u.name is never registered! Element u (label Uni) exports properties id, uni_name
```

A property can also be written without its element variable, as `uni_name`, when exactly one element of the pattern has a property of that name. When several have it, qualify it with the element variable.

### Label

The label can be used to reference the vertex or edge table in future PGQ queries. However, it is completely optional and when omitted the original table name can be used in PGQ queries. It can be useful to make abbreviations of table names. In the following example, no label is specified for `Person`, but for `Person_knows_Person` we create the label `Knows`.

```sql
CREATE PROPERTY GRAPH snb
VERTEX TABLES (
  Person
)
EDGE TABLES (
	Person_knows_person SOURCE KEY (Person1Id) REFERENCES Person (id)
                      DESTINATION KEY (Person2Id) REFERENCES Person (id)
                      LABEL Knows
);

FROM GRAPH_TABLE (snb
    MATCH (p:Person)-[k:Knows]->(p2:Person)
    COLUMNS (p.id, p2.id)
    )
LIMIT 1;
```

```sql { .yaml .no-copy }
┌───────┬────────────────┐
│  id   │      id_1      │
│ int64 │     int64      │
├───────┼────────────────┤
│    14 │ 10995116277782 │
└───────┴────────────────┘
```

### Qualified names

Vertex and edge tables can be qualified with a schema or an attached database, for example `VERTEX TABLES (s.Person)`. The property graph name can be qualified too: `CREATE PROPERTY GRAPH s.snb ...` creates the graph in schema `s`. Unqualified graphs are created in the `main` schema.

The `REFERENCES` of an edge table names one of the vertex tables of the graph, by its table name or its alias. It does not have to be qualified the way the vertex table list is: a reference is matched to the table it resolves to in the database. In the following graph `Person` is listed without a schema, and the edges reference it as `main.Person` and `memory.main.Person`:

```sql
CREATE SCHEMA archive;
CREATE TABLE Person (id BIGINT, name VARCHAR);
INSERT INTO Person VALUES (1, 'Ana'), (2, 'Ben');
CREATE TABLE archive.Person (id BIGINT, name VARCHAR);
CREATE TABLE knows (src BIGINT, dst BIGINT);
INSERT INTO knows VALUES (1, 2);

CREATE PROPERTY GRAPH social
VERTEX TABLES (Person)
EDGE TABLES (
  knows SOURCE KEY (src) REFERENCES main.Person (id)
        DESTINATION KEY (dst) REFERENCES memory.main.Person (id)
);

FROM GRAPH_TABLE (social
  MATCH (a:Person)-[k:knows]->(b:Person)
  COLUMNS (a.name AS a_name, b.name AS b_name)
);
```
```sql { .yaml .no-copy }
┌─────────┬─────────┐
│ a_name  │ b_name  │
│ varchar │ varchar │
├─────────┼─────────┤
│ Ana     │ Ben     │
└─────────┴─────────┘
```

A reference that resolves to a table that is not a vertex table of the graph fails, also when a vertex table has the same name in another schema. With `REFERENCES archive.Person (id)` in the graph above:

```sql { .yaml .no-copy }
Invalid Error: Table 'archive.Person' not found in the property graph social.
```

When the vertex table list has two tables of the same name in different schemas, such as `VERTEX TABLES (Person, archive.Person LABEL OldPerson)`, qualify the reference to pick one: `REFERENCES archive.Person (id)` connects the edge to `OldPerson`, `REFERENCES main.Person (id)` to `Person`. When the same table is listed twice under different aliases, as in `VERTEX TABLES (Person AS p1 LABEL x, Person AS p2 LABEL y)`, a qualified reference such as `main.Person` is ambiguous and fails; reference the table by its alias instead:

```sql { .yaml .no-copy }
Binder Error: Vertex table name "Person" is ambiguous in property graph g; the table is listed more than once; reference it by its alias
```

Property graph names are unique within a database, so an unqualified name such as `snb` refers to the graph regardless of its schema. A qualified name, in `GRAPH_TABLE`, `ALTER`, `DROP`, `DESCRIBE`, `SUMMARIZE` or a [graph function](graph_functions.md#naming-the-graph), has to match the catalog and schema the graph was created in.

The catalog of a graph is the current name of its database, not the name the database had when the graph was created. After you copy or rename the database file, or move it with `EXPORT DATABASE` and `IMPORT DATABASE`, the graph is found under the new name. For a graph created in `first.db`, exported and imported into `second.db`:

```sql
EXPORT DATABASE 'export_dir';
-- start DuckDB with second.db and load DuckPGQ
IMPORT DATABASE 'export_dir';
SELECT count(*) FROM GRAPH_TABLE (second.main.g MATCH (p:Person) COLUMNS (p.id));
```

```sql { .yaml .no-copy }
┌──────────────┐
│ count_star() │
│    int64     │
├──────────────┤
│            2 │
└──────────────┘
```

`DESCRIBE PROPERTY GRAPH g` reports `second` as `property_graph_catalog`, and the old name no longer resolves: `first.main.g` fails with `Property graph "first".main.g does not exist`. A graph created on another attached database, as in `CREATE PROPERTY GRAPH other.main.og ...`, keeps that database's name. A graph defined with an earlier version of DuckPGQ keeps the name of the database it was created in until it is written again, with `ALTER PROPERTY GRAPH` or by dropping and creating it.

Temporary property graphs (`CREATE TEMPORARY PROPERTY GRAPH`) are not supported.

## DESCRIBE

Once you have created a property graph, you can use `DESCRIBE PROPERTY GRAPH` to show information about it. `DESC PROPERTY GRAPH` and `SHOW PROPERTY GRAPH` are equivalent. It returns one row per vertex and edge table, with these columns:

- `property_graph`, `property_graph_catalog`, `property_graph_schema`: the graph and where it is stored.
- `is_vertex_table`, and `table_catalog`, `table_schema`, `table_name`: the table, as it resolves in the database.
- `label`, and for [inheritance](#inheritance) the `discriminator` column and the `sub_labels`.
- For edge tables, of the source and the destination: the vertex table (`source_table_catalog`, `source_table_schema`, `source_table`), its label (`source_label`), and the key columns (`source_pk` in the vertex table, `source_fk` in the edge table); the same with `destination_`.
- `properties`: a list of structs with the `name` of each property, the `column_name` it reads and its `type`.

The statement can be used as a subquery, so you can select what you need. For the property graph `snb` created above:

```sql
SELECT table_name, label, is_vertex_table, source_label, source_fk, destination_label, destination_fk
FROM (DESCRIBE PROPERTY GRAPH snb);
```

```sql { .yaml .no-copy }
┌─────────────────────┬─────────┬─────────────────┬──────────────┬─────────────┬───────────────────┬────────────────┐
│     table_name      │  label  │ is_vertex_table │ source_label │  source_fk  │ destination_label │ destination_fk │
│       varchar       │ varchar │     boolean     │   varchar    │  varchar[]  │      varchar      │   varchar[]    │
├─────────────────────┼─────────┼─────────────────┼──────────────┼─────────────┼───────────────────┼────────────────┤
│ Person              │ Person  │ true            │ NULL         │ NULL        │ NULL              │ NULL           │
│ Person_knows_person │ Knows   │ false           │ Person       │ [Person1Id] │ Person            │ [Person2Id]    │
└─────────────────────┴─────────┴─────────────────┴──────────────┴─────────────┴───────────────────┴────────────────┘
```

The same information is available through the table function `describe_property_graph('snb')`. To list the properties of one table:

```sql
SELECT table_name, unnest(properties, recursive := true)
FROM describe_property_graph('snb')
WHERE table_name = 'Person';
```

## SUMMARIZE

`SUMMARIZE PROPERTY GRAPH` computes statistics for every vertex and edge table in a property graph:

- Vertex tables: `vertex_count`.
- Edge tables: `edge_count`, the number of distinct sources and destinations (`unique_source_count`, `unique_destination_count`), the number of vertices without outgoing or incoming edges (`isolated_sources`, `isolated_destinations`), and the average, minimum, maximum, and quartiles of the in-degree and out-degree (`avg_in_degree`, `min_in_degree`, `max_in_degree`, `q25_in_degree`, `q50_in_degree`, `q75_in_degree`, and the same for `out_degree`).

Like `DESCRIBE`, it can be used as a subquery to select specific statistics:

```sql
SELECT table_name, vertex_count, edge_count, isolated_sources, avg_out_degree, max_out_degree
FROM (SUMMARIZE PROPERTY GRAPH snb);
```

```sql { .yaml .no-copy }
┌─────────────────────┬──────────────┬────────────┬──────────────────┬────────────────────┬────────────────┐
│     table_name      │ vertex_count │ edge_count │ isolated_sources │   avg_out_degree   │ max_out_degree │
│       varchar       │    int64     │   int64    │      int64       │       double       │     int64      │
├─────────────────────┼──────────────┼────────────┼──────────────────┼────────────────────┼────────────────┤
│ Person              │           50 │       NULL │             NULL │               NULL │           NULL │
│ Person_knows_person │         NULL │         83 │               22 │ 2.9642857142857144 │             13 │
└─────────────────────┴──────────────┴────────────┴──────────────────┴────────────────────┴────────────────┘
```

The table function `summarize_property_graph('snb')` returns the same result.

## DROP

Delete a property graph with the name `pg`

```sql
DROP PROPERTY GRAPH pg
```

Delete a property graph with the name `pg`; do not throw an error if the property graph does not exist: 

```sql
DROP PROPERTY GRAPH IF EXISTS pg
```

Adding `IF EXISTS` will not throw an error if `<property graph name>` does not exist.
Omitting this will result in a `Binder Error` if the `<property graph name>` does not exist.

## ALTER

`ALTER PROPERTY GRAPH` adds and drops vertex and edge tables, and adds and drops properties, without redefining the whole graph:

```sql
ALTER PROPERTY GRAPH <property graph name> ADD VERTEX TABLES ( <vertex table> [, ...] ) [ ADD EDGE TABLES ( <edge table> [, ...] ) ];
ALTER PROPERTY GRAPH <property graph name> ADD EDGE TABLES ( <edge table> [, ...] );
ALTER PROPERTY GRAPH <property graph name> DROP { VERTEX | EDGE } TABLES ( <table name> [, ...] ) [ CASCADE | RESTRICT ];
ALTER PROPERTY GRAPH <property graph name> ALTER { VERTEX | EDGE } TABLE <table name>
    ALTER LABEL <label> ADD PROPERTIES ( <column> [ AS <property name> ] [, ...] );
ALTER PROPERTY GRAPH <property graph name> ALTER { VERTEX | EDGE } TABLE <table name>
    ALTER LABEL <label> DROP PROPERTIES ( <property name> [, ...] ) [ CASCADE | RESTRICT ];
```

Tables added with `ALTER` are written as in [`CREATE`](#create) and checked in the same way, including the check that [edges reference existing vertices](#edges-must-reference-existing-vertices). An added edge table can reference vertex tables that are already in the graph. For example, to add companies and who works where to a graph `school` that has a `Student` vertex table:

```sql
CREATE TABLE Company (id BIGINT PRIMARY KEY, name VARCHAR);
CREATE TABLE workAt (student_id BIGINT, company_id BIGINT);

ALTER PROPERTY GRAPH school
  ADD VERTEX TABLES (Company)
  ADD EDGE TABLES (
    workAt SOURCE KEY (student_id) REFERENCES Student (id)
           DESTINATION KEY (company_id) REFERENCES Company (id)
           LABEL WorksAt
  );
```

Element tables are named by their table name (not by their label or alias), qualified with a schema or catalog when tables of several schemas share the name.

- `DROP VERTEX TABLES` is `RESTRICT` by default: it fails while an edge table references the vertex table, with `Binder Error: Cannot drop vertex table "Company" of property graph school: edge table "workAt" references it. Drop the edge table first or use CASCADE`. With `CASCADE`, those edge tables are dropped too. The last vertex table of a graph cannot be dropped; use [`DROP PROPERTY GRAPH`](#drop) instead.
- Properties belong to the table, so `<label>` may be its label or one of its [sublabels](#inheritance). Property names must be unique within a table, but one column can be added under several names. For example, `ALTER PROPERTY GRAPH school ALTER VERTEX TABLE Company ALTER LABEL Company ADD PROPERTIES (name AS company_name);` lets queries use `c.company_name`.
- Views that use a property or a table are not tracked, so `RESTRICT` on `DROP PROPERTIES` does not fail for them; such a view fails when it is next queried.
- Adding and dropping labels (`ADD LABEL`, `DROP LABEL`) is not supported.

## Transactions

`CREATE`, `ALTER` and `DROP PROPERTY GRAPH` take part in the transaction they run in. The change is visible at once on the connection that made it, and to other connections when the transaction commits. `ROLLBACK` restores the previous definition:

```sql
BEGIN;
DROP PROPERTY GRAPH campus;
ROLLBACK;
PRAGMA show_property_graphs;
```

```sql { .yaml .no-copy }
┌────────────────┐
│ property_graph │
│    varchar     │
├────────────────┤
│ campus         │
└────────────────┘
```

When two transactions change the same property graph at the same time, no conflict is reported: the one that commits last wins.

## Read-only databases

On a database opened in read-only mode, for example with `duckdb -readonly social.db`, the property graphs stored in it can be queried, described and listed, but not changed. `CREATE`, `ALTER` and `DROP PROPERTY GRAPH` fail before they run, with the error DuckDB gives for `DROP TABLE`, and the graph stays as it was:

```sql
LOAD duckpgq;
FROM GRAPH_TABLE (social
  MATCH (a:Person)-[k:Knows]->(b:Person)
  COLUMNS (a.name AS person, b.name AS knows));
DROP PROPERTY GRAPH social;
```

```sql { .yaml .no-copy }
┌─────────┬─────────┐
│ person  │  knows  │
│ varchar │ varchar │
├─────────┼─────────┤
│ Ana     │ Bo      │
└─────────┴─────────┘
Invalid Input Error: Cannot execute statement of type "DROP" on database "social" which is attached in read-only mode!
```

`CREATE PROPERTY GRAPH` and `ALTER PROPERTY GRAPH` report the statement type `CREATE`. As with `DROP TABLE`, `DROP PROPERTY GRAPH IF EXISTS` of a graph that does not exist succeeds, and without `IF EXISTS` the missing graph is reported.

What counts is the database the definitions are stored in, which is the database DuckDB was started with (see [Property graphs over attached databases](#create)). When that database is writable, a property graph can be created over the tables of a read-only attached database and queried as usual.

## Listing property graphs

To list the property graphs in the database, use the [`show_property_graphs`](pragma.md#show_property_graphs) pragma:

```sql
PRAGMA show_property_graphs;
```
