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

### Element syntax

Each vertex `(a:Person)` and edge `[k:Knows]` consists of an optional variable name and an optional label:

- The variable name (`a`, `k`) is needed only to refer to the element elsewhere in the query. Anonymous elements such as `()`, `(:Person)`, `[]` and `[:Knows]` are allowed, and so are the short edge forms `->`, `<-`, `-` and `<->` for an edge without variable or label. Anonymous elements are left out of the columns returned without `COLUMNS` or with `COLUMNS (*)`.
- The label is written as `:label` or `IS label`, for example `(a IS Person)`. Labels and variable names are case-insensitive, as identifiers are elsewhere in DuckDB.
- Several labels can be combined with `|`: `(x:Student|University)` matches a vertex of either table, `-[e:Knows|StudyAt]->` an edge of either. A property that only some of the tables have is `NULL` for the others.
- A `WHERE` clause inside the element filters that element, for example `(a:Person WHERE a.firstName = 'Jan')` or `[k:Knows WHERE k.creationDate > '2012-01-01']`.
- A variable that occurs more than once in a `MATCH` denotes the same element. It only needs its label in one of the places.

When an element has no label, DuckPGQ works out its table from the pattern, if exactly one table fits:

- A vertex next to a labelled edge gets the vertex table that edge leads to; a vertex with no labelled edge next to it gets the only vertex table of the graph.
- An edge gets the only edge table that connects the tables of its two vertices in the direction of the pattern.

If no table or more than one fits, the query fails with an error that names the candidates, for example `Binder Error: Vertex pattern (b) has no label and property graph school has 2 vertex tables (Student, University); specify a label`.

The examples in this section use a small graph of students and the universities they study at:

```sql
CREATE TABLE Student (id BIGINT PRIMARY KEY, name VARCHAR);
CREATE TABLE University (id BIGINT PRIMARY KEY, name VARCHAR);
CREATE TABLE know (src BIGINT, dst BIGINT, since INTEGER);
CREATE TABLE studyAt (student_id BIGINT, university_id BIGINT);
INSERT INTO Student VALUES (1, 'Ana'), (2, 'Ben'), (3, 'Cas'), (4, 'Dee');
INSERT INTO University VALUES (10, 'UvA'), (11, 'VU');
INSERT INTO know VALUES (1, 2, 2019), (2, 3, 2021), (3, 4, 2023), (1, 3, 2020);
INSERT INTO studyAt VALUES (1, 10), (2, 11);

CREATE PROPERTY GRAPH school
VERTEX TABLES (Student, University)
EDGE TABLES (
  know SOURCE KEY (src) REFERENCES Student (id)
       DESTINATION KEY (dst) REFERENCES Student (id)
       LABEL Knows,
  studyAt SOURCE KEY (student_id) REFERENCES Student (id)
          DESTINATION KEY (university_id) REFERENCES University (id)
          LABEL StudyAt
);
```

The universities of the people Ana knows, without naming the person in between or the edges:

```sql
FROM GRAPH_TABLE (school
  MATCH (a:Student WHERE a.name = 'Ana')-[:Knows]->()-[]->(u:University)
  COLUMNS (u.name)
);
```

```sql { .yaml .no-copy }
┌─────────┐
│  name   │
│ varchar │
├─────────┤
│ VU      │
└─────────┘
```

Everything Ana is connected to, with a label disjunction on the edge and on the vertex:

```sql
FROM GRAPH_TABLE (school
  MATCH (a:Student WHERE a.name = 'Ana')-[e:Knows|StudyAt]->(b:Student|University)
  COLUMNS (b.name, element_id(e) AS edge)
)
ORDER BY name;
```

```sql { .yaml .no-copy }
┌─────────┬───────────────────────────────────────┐
│  name   │                 edge                  │
│ varchar │ struct("label" varchar, rowid bigint) │
├─────────┼───────────────────────────────────────┤
│ Ben     │ {'label': Knows, 'rowid': 0}          │
│ Cas     │ {'label': Knows, 'rowid': 3}          │
│ UvA     │ {'label': StudyAt, 'rowid': 0}        │
└─────────┴───────────────────────────────────────┘
```

A label disjunction cannot be used on a quantified edge, nor on an optional edge (`->?`) or the vertex after it.

### Element identifiers and match numbers

`element_id(x)` of a vertex or edge variable returns a `STRUCT(label VARCHAR, rowid BIGINT)`: the label of the element's table and the `rowid` of its row. It identifies the element in the graph, so two variables denote the same element exactly when their `element_id`s are equal, also across tables. It can be used in `COLUMNS`, in `WHERE` and in an element-local `WHERE`.

`matchnum()` in `COLUMNS` numbers the matches of the pattern, as a `BIGINT`. The numbers are unique but not consecutive when the pattern uses a label disjunction over several tables.

```sql
FROM GRAPH_TABLE (school
  MATCH (x:Student|University)
  COLUMNS (x.name, element_id(x) AS id, matchnum() AS m)
)
ORDER BY name;
```

```sql { .yaml .no-copy }
┌─────────┬───────────────────────────────────────┬───────┐
│  name   │                  id                   │   m   │
│ varchar │ struct("label" varchar, rowid bigint) │ int64 │
├─────────┼───────────────────────────────────────┼───────┤
│ Ana     │ {'label': Student, 'rowid': 0}        │     1 │
│ Ben     │ {'label': Student, 'rowid': 1}        │     3 │
│ Cas     │ {'label': Student, 'rowid': 2}        │     5 │
│ Dee     │ {'label': Student, 'rowid': 3}        │     7 │
│ UvA     │ {'label': University, 'rowid': 0}     │     2 │
│ VU      │ {'label': University, 'rowid': 1}     │     4 │
└─────────┴───────────────────────────────────────┴───────┘
```

`element_id` is not available for the variable of a quantified edge, nor for an undirected edge `-[e]-`. On a path variable, `element_id(p)` returns a list of `rowid`s instead (see [Retrieving the path](#retrieving-the-path)).

### Vertices without a label

A vertex can be written without a label when the pattern decides its table. DuckPGQ picks the table in this order:

- The label written on another occurrence of the same variable in the `MATCH`.
- The label with the same name as the variable: `(person)` is read as `(person:person)`.
- The vertex table that the labelled edges next to the vertex can end at. After `-[w:WorksAt]->` this is the destination table of `WorksAt`, before it the source table; for `-[]-` either end fits. When the vertex at the other end of the edge has a label, that end has to fit too. When a variable occurs several times, the edges next to all occurrences are taken together.
- The only vertex table of the graph, when there is just one.

The following graph has three vertex tables. In each query the labelled edge fixes the table of the vertices without a label:

```sql
CREATE TABLE Person (id INTEGER, name VARCHAR);
INSERT INTO Person VALUES (1, 'Ann'), (2, 'Bob'), (3, 'Cas');
CREATE TABLE Company (id INTEGER, name VARCHAR);
INSERT INTO Company VALUES (10, 'Acme'), (11, 'Bolt');
CREATE TABLE City (id INTEGER, name VARCHAR);
INSERT INTO City VALUES (20, 'Delft'), (21, 'Ede');
CREATE TABLE worksAt (pid INTEGER, cid INTEGER);
INSERT INTO worksAt VALUES (1, 10), (2, 11);
CREATE TABLE livesIn (pid INTEGER, cid INTEGER);
INSERT INTO livesIn VALUES (1, 20), (3, 21);

CREATE PROPERTY GRAPH social
VERTEX TABLES (Person, Company, City)
EDGE TABLES (
    worksAt SOURCE KEY (pid) REFERENCES Person (id)
            DESTINATION KEY (cid) REFERENCES Company (id) LABEL WorksAt,
    livesIn SOURCE KEY (pid) REFERENCES Person (id)
            DESTINATION KEY (cid) REFERENCES City (id) LABEL LivesIn
);

FROM GRAPH_TABLE (social
  MATCH (p:Person)-[w:WorksAt]->(c)
  COLUMNS (p.name AS person, c.name AS company)
) ORDER BY person;
```

```sql { .yaml .no-copy }
┌─────────┬─────────┐
│ person  │ company │
│ varchar │ varchar │
├─────────┼─────────┤
│ Ann     │ Acme    │
│ Bob     │ Bolt    │
└─────────┴─────────┘
```

Here `p` needs no label either: it is the source of both `WorksAt` and `LivesIn`, so it is a `Person`, `c` is a `Company` and `t` a `City`:

```sql
FROM GRAPH_TABLE (social
  MATCH (p)-[w:WorksAt]->(c), (p)-[l:LivesIn]->(t)
  COLUMNS (p.name AS person, c.name AS company, t.name AS city)
);
```

```sql { .yaml .no-copy }
┌─────────┬─────────┬─────────┐
│ person  │ company │  city   │
│ varchar │ varchar │ varchar │
├─────────┼─────────┼─────────┤
│ Ann     │ Acme    │ Delft   │
└─────────┴─────────┴─────────┘
```

With a label disjunction on the edge, the vertex takes the table that fits each edge table, so `x` below is a `Company` for `WorksAt` and a `City` for `LivesIn`:

```sql
FROM GRAPH_TABLE (social
  MATCH (p:Person)-[e:WorksAt|LivesIn]->(x)
  COLUMNS (p.name AS person, x.name AS place)
) ORDER BY person, place;
```

```sql { .yaml .no-copy }
┌─────────┬─────────┐
│ person  │  place  │
│ varchar │ varchar │
├─────────┼─────────┤
│ Ann     │ Acme    │
│ Ann     │ Delft   │
│ Bob     │ Bolt    │
│ Cas     │ Ede     │
└─────────┴─────────┘
```

When more than one vertex table fits, or none does, the query fails and asks for a label. In `(a)-[w:WorksAt]-(b)` the edge has no direction and neither end has a label, so `a` could be a `Person` or a `Company`:

```sql { .yaml .no-copy }
Binder Error: Vertex pattern (a) has no label and is ambiguous: vertex tables Person, Company are all endpoints of -[w:WorksAt]-; specify a label
```

Labelling one end is enough: `(c)-[w:WorksAt]-(p:Person)` makes `c` a `Company`. A vertex with no labelled edge next to it, such as `(a)` alone in this graph, fails with `has 3 vertex tables (Person, Company, City); specify a label`.

The table is only inferred from labels written in the `MATCH`. It is not passed on along a chain of vertices and edges without labels, and an edge without a label does not decide the table of its endpoints: `(p:Person)-[k]->(c)` still needs a label on `c` or `k`.

### Edge directions

The previous query featured a right-directed edge, `()-[]->()`, meaning that the left node pattern is the source, and the right is the destination.

DuckPGQ also supports the following edge types:

- Left-directed edge: `()<-[]-()`
    - The source of the edge is on the right side, the destination is on the left side.
- Any-directed edge: `()-[]-()`
    - The relationship can exist in any direction.
- Left-right-directed edge: `()<-[]->()`
    - The relationship must exist in both directions.

### Filtering on the whole pattern

Besides the element-local `WHERE`, a `WHERE` clause after the pattern can refer to all variables in the pattern, including edges:

```sql
FROM GRAPH_TABLE (snb
  MATCH (a:Person)-[k:Knows]->(b:Person)
  WHERE a.firstName = 'Jan' AND b.firstName <> 'Ali'
  COLUMNS (b.firstName, k.creationDate)
);
```

```sql { .yaml .no-copy }
┌───────────┬────────────────────────────┐
│ firstName │        creationDate        │
│  varchar  │  timestamp with time zone  │
├───────────┼────────────────────────────┤
│ Otto      │ 2012-06-14 14:43:25.817+02 │
│ Bryn      │ 2012-09-23 01:53:26.452+02 │
│ Hans      │ 2012-06-30 02:45:34.905+02 │
└───────────┴────────────────────────────┘
```

### Longer and multiple patterns

Patterns can chain any number of edges. Several patterns can also be listed in one `MATCH`, separated by commas. Variables that appear in more than one pattern refer to the same element. The following two queries both return the friends of friends of Jan:

```sql
FROM GRAPH_TABLE (snb
  MATCH (a:Person WHERE a.firstName = 'Jan')-[k:Knows]->(b:Person)-[k2:Knows]->(c:Person)
  COLUMNS (b.firstName AS friend, c.firstName AS friend_of_friend)
);

FROM GRAPH_TABLE (snb
  MATCH (a:Person WHERE a.firstName = 'Jan')-[k:Knows]->(b:Person),
        (b:Person)-[k2:Knows]->(c:Person)
  COLUMNS (b.firstName AS friend, c.firstName AS friend_of_friend)
);
```

### The COLUMNS clause

`COLUMNS` selects the columns returned by the `GRAPH_TABLE` and accepts any expression over the pattern variables, including aliases (`b.firstName AS friend`) and stars (`b.*`).

The `COLUMNS` clause is optional. Without it, the columns of every named vertex in the pattern are returned. Duplicate column names get a suffix, for example `firstName` and `firstName_1`.

A property that has been given a name of its own in the property graph (`PROPERTIES (name AS uni_name)`) is referred to by that name, and a property without its element variable (`uni_name` instead of `u.uni_name`) is accepted when only one element of the pattern has it. See [Properties](property_graph.md#properties).

### Optional edges

An edge followed by `?` is optional: rows for which no such edge exists are kept, with `NULL` for the edge and for the vertex after it, like a `LEFT JOIN`. With the `school` graph from [Element syntax](#element-syntax), every student with the university they study at, if any:

```sql
FROM GRAPH_TABLE (school
  MATCH (s:Student)-[sa:StudyAt]->?(u:University)
  COLUMNS (s.name AS student, u.name AS university)
)
ORDER BY student;
```

```sql { .yaml .no-copy }
┌─────────┬────────────┐
│ student │ university │
│ varchar │  varchar   │
├─────────┼────────────┤
│ Ana     │ UvA        │
│ Ben     │ VU         │
│ Cas     │ NULL       │
│ Dee     │ NULL       │
└─────────┴────────────┘
```

An element-local `WHERE` in the optional part restricts what is matched without removing rows: with `->?(u:University WHERE u.name = 'UvA')`, Ben is still returned, with `NULL` as university. The `WHERE` after the pattern filters the result as usual, so `WHERE u.id IS NULL` returns only the students without a university.

The limits of optional edges:

- The optional edge must be the last edge of its path pattern. Several optional edges from one vertex are written as separate patterns: `MATCH (s:Student)-[sa:StudyAt]->?(u:University), (s:Student)-[w:WorksAt]->?(c:Company)`.
- The variables of the optional edge and of the vertex after it cannot occur anywhere else in the `MATCH`.
- An optional edge cannot be part of a path that has a path variable (`p = ...`).

`?` makes an edge optional only when it follows the edge directly; the quantifier `{0,1}` is not optional in this sense (see [Quantifiers](#quantifiers)). `OPTIONAL MATCH` is not supported.

## Path-finding
Another significant feature of SQL/PGQ is the introduction of a more concise syntax for path-finding within a query. This enables us to find the shortest path length between any pairs of nodes in the graph.

DuckPGQ supports finding `ANY SHORTEST` path between nodes, which is non-deterministic: when several shortest paths exist, any one of them is returned.

To query the shortest path length between Jan and the first five persons sorted alphabetically, use the following query:

``` sql
FROM GRAPH_TABLE (snb
    MATCH p = ANY SHORTEST (a:Person WHERE a.firstName = 'Jan')-[k:knows]->+(b:Person)
    COLUMNS (path_length(p) AS length, b.firstName)
  )
ORDER BY firstName, length
LIMIT 5;
```

The result will be:

```sql { .yaml .no-copy }
┌────────┬─────────────┐
│ length │  firstName  │
│ int64  │   varchar   │
├────────┼─────────────┤
│      3 │ Abdul Haris │
│      2 │ Aleksandr   │
│      2 │ Alexei      │
│      1 │ Ali         │
│      2 │ Ali         │
└────────┴─────────────┘
```

There are two persons named Ali in the dataset, which is why the name appears twice.

### Quantifiers

The previous query showed the `+` syntax, which is syntactic sugar for finding the paths with a lower bound of 1, and no upper bound. This can also be denoted as `()-[]->{1,}()`.

The supported quantifiers are:

| Quantifier | Lower bound | Upper bound |
|------------|-------------|-------------|
| `*`        | 0           | none        |
| `+`        | 1           | none        |
| `{n}`      | `n`         | `n`         |
| `{n,m}`    | `n`         | `m`         |
| `{n,}`     | `n`         | none        |
| `{,m}`     | 0           | `m`         |

Quantifiers can be used on edges with any direction, for example `-[k:Knows]-*` to search the graph as undirected.

A lower bound of 0 also matches the source vertex itself as a path of length 0, and `{0,0}` matches only that: the vertices on both sides are the same, and the path has length 0 and no edges. Quantifiers with an upper bound of 1 (`{0,1}`, `{,1}`) currently match only paths of length 1. The `?` after an edge is not a quantifier but makes the edge [optional](#optional-edges).

DuckPGQ returns one row for each pair of matched source and destination vertices. With `ANY SHORTEST`, the path returned is the shortest walk whose length lies within the bounds; vertices and edges may repeat on it, so a vertex can reach itself through a cycle. With the `school` graph from [Element syntax](#element-syntax), Ana knows Cas directly, but with `{2,3}` the path through Ben is returned:

```sql
FROM GRAPH_TABLE (school
    MATCH p = ANY SHORTEST (a:Student WHERE a.name = 'Ana')-[k:Knows]->{2,3}(b:Student)
    COLUMNS (b.name, path_length(p) AS length, vertices(p))
  )
ORDER BY name;
```

```sql { .yaml .no-copy }
┌─────────┬────────┬─────────────┐
│  name   │ length │ vertices(p) │
│ varchar │ int64  │   int64[]   │
├─────────┼────────┼─────────────┤
│ Cas     │      2 │ [0, 1, 2]   │
│ Dee     │      2 │ [0, 2, 3]   │
└─────────┴────────┴─────────────┘
```

A `WHERE` inside a quantified edge applies to every edge of the path. It can only refer to the properties of that edge. The people Ana reaches through friendships made in 2020 or later:

```sql
FROM GRAPH_TABLE (school
    MATCH p = ANY SHORTEST (a:Student WHERE a.name = 'Ana')-[k:Knows WHERE k.since >= 2020]->+(b:Student)
    COLUMNS (b.name, path_length(p) AS length)
  )
ORDER BY name;
```

```sql { .yaml .no-copy }
┌─────────┬────────┐
│  name   │ length │
│ varchar │ int64  │
├─────────┼────────┤
│ Cas     │      1 │
│ Dee     │      2 │
└─────────┴────────┘
```

A pattern can have several quantified edges, and a query can contain several `GRAPH_TABLE`s with quantified edges, for example in a `UNION` or a join. A quantified edge can also connect two different vertex tables, such as `StudyAt` from `Student` to `University`. Searched in one direction, such a path cannot be longer than one edge; searched in any direction (`-[s:StudyAt]-{2,2}`), it alternates between the two tables, so it finds, for instance, the students who share a university.

The limits of quantified edges:

- A label disjunction (`-[e:A|B]->*`) and the both-directions edge `<-[]->` cannot be quantified.
- With `ANY SHORTEST`, a pattern with two quantified edges returns one row per intermediate vertex rather than one per pair of endpoints.

A quantifier with an upper bound can also be used without `ANY SHORTEST`. A quantifier without an upper bound (`*`, `+`, `{n,}`) requires `ANY SHORTEST`, since otherwise the number of results could be infinite.

### Path modes and search prefixes

The parser accepts the full set of SQL/PGQ search prefixes and path modes, but only the following are implemented:

| Syntax | Supported |
|--------|-----------|
| `ANY SHORTEST` | Yes |
| `WALK` (the default path mode) | Yes |
| `ALL SHORTEST` | Not yet |
| `SHORTEST k` | Not yet |
| `TRAIL`, `SIMPLE`, `ACYCLIC` | Not yet |

Using a prefix or path mode that is not implemented yet results in a `Not implemented Error`.

### Retrieving the path

DuckPGQ also allows you to retrieve the `rowid`’s of the nodes and edges that are on the shortest path by adding `element_id(<path variable>)` in the `COLUMNS` clause.

Other options are:

- `vertices(<path variable>)` : Returns the `rowid` ’s of the vertices on the shortest path.
- `edges(<path variable>)` : Returns the `rowid` ’s of the edges on the shortest path.
- `path_length(<path variable>)`: Returns the path length of the shortest path.

The following query shows an example:

``` sql
FROM GRAPH_TABLE (snb
    MATCH p = ANY SHORTEST (a:Person WHERE a.firstName = 'Jan')-[k:knows]->+(b:Person)
    COLUMNS (element_id(p), vertices(p), edges(p), path_length(p) AS length, b.firstName)
  )
ORDER BY firstName, length
LIMIT 5;
```

The result will be:

```sql { .yaml .no-copy }
┌───────────────────────────┬────────────────┬─────────────┬────────┬─────────────┐
│       element_id(p)       │  vertices(p)   │  edges(p)   │ length │  firstName  │
│          int64[]          │    int64[]     │   int64[]   │ int64  │   varchar   │
├───────────────────────────┼────────────────┼─────────────┼────────┼─────────────┤
│ [1, 3, 5, 22, 26, 66, 44] │ [1, 5, 26, 44] │ [3, 22, 66] │      3 │ Abdul Haris │
│ [1, 5, 33, 79, 39]        │ [1, 33, 39]    │ [5, 79]     │      2 │ Aleksandr   │
│ [1, 3, 5, 24, 32]         │ [1, 5, 32]     │ [3, 24]     │      2 │ Alexei      │
│ [1, 3, 5]                 │ [1, 5]         │ [3]         │      1 │ Ali         │
│ [1, 3, 5, 21, 21]         │ [1, 5, 21]     │ [3, 21]     │      2 │ Ali         │
└───────────────────────────┴────────────────┴─────────────┴────────┴─────────────┘
```

To turn the `rowid`'s back into rows, `unnest` the list and join it with the vertex or edge table on `rowid`. See the *Shortest Route Between Airports* example on the [home page](../index.md).

## Views and prepared statements

- `GRAPH_TABLE` queries can be prepared, with SQL `PREPARE` or through the prepared statements of a client API, and can take parameters such as `(a:Person WHERE a.id = $1)`.
- `CREATE PROPERTY GRAPH` and the other property graph statements cannot be prepared with SQL `PREPARE` (`Parser Error: EXTENSION_STATEMENT is not a preparable statement`), but they can through the prepared statements of a client API.
- A `GRAPH_TABLE` query can also be run through DuckDB's `query()` table function, for example `FROM query('FROM GRAPH_TABLE (school MATCH (a:Student) COLUMNS (a.name))')`.
- Views over a `GRAPH_TABLE` can only be created in an in-memory database. In a file-backed database, `CREATE VIEW` fails with `Cannot serialize a table function with process-local bind input`. Queries that read the view also need the grammar to be active.
