# Pattern Matching

A pattern-matching query describes a pattern of vertices and edges in the `MATCH` clause of a `GRAPH_TABLE`. [SQL/PGQ](sql_pgq.md#pattern-matching-queries) shows a first example; this page describes the parts of a pattern.

Some examples use the `snb` property graph created in [SQL/PGQ](sql_pgq.md#creating-the-property-graph).

## Element syntax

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

## Element identifiers and match numbers

`element_id(x)` of a vertex or edge variable returns a `STRUCT(label VARCHAR, rowid BIGINT)`: the label of the element's table and the `rowid` of its row. It identifies the element in the graph, so two variables denote the same element exactly when their `element_id`s are equal, also across tables; [`SAME`](#same-and-different-elements) tests that directly. It can be used in `COLUMNS`, in `WHERE` and in an element-local `WHERE`.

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

`element_id` is not available for the variable of a quantified edge. On a path variable, `element_id(p)` returns a list of `rowid`s instead (see [Retrieving the path](path_finding.md#retrieving-the-path)).

## Vertices without a label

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

## Edge directions

The previous query featured a right-directed edge, `()-[]->()`, meaning that the left node pattern is the source, and the right is the destination.

DuckPGQ also supports the following edge types:

- Left-directed edge: `()<-[]-()`
    - The source of the edge is on the right side, the destination is on the left side.
- Any-directed edge: `()-[]-()`
    - The relationship can exist in any direction.
- Left-right-directed edge: `()<-[]->()`
    - The relationship must exist in both directions.

An any-directed edge matches each stored edge once in each direction, but its variable always stands for the row as it is stored: `k.src` and `k.dst` are the stored keys, also when the edge is traversed from its destination to its source, and `element_id(k)` is the edge's own `rowid`. With the `school` graph from [Element syntax](#element-syntax), the students Cas knows, in either direction:

```sql
FROM GRAPH_TABLE (school
  MATCH (a:Student WHERE a.name = 'Cas')-[k:Knows]-(b:Student)
  COLUMNS (b.name, k.src, k.dst, element_id(k) AS edge)
)
ORDER BY name;
```

```sql { .yaml .no-copy }
┌─────────┬───────┬───────┬───────────────────────────────────────┐
│  name   │  src  │  dst  │                 edge                  │
│ varchar │ int64 │ int64 │ struct("label" varchar, rowid bigint) │
├─────────┼───────┼───────┼───────────────────────────────────────┤
│ Ana     │     1 │     3 │ {'label': Knows, 'rowid': 3}          │
│ Ben     │     2 │     3 │ {'label': Knows, 'rowid': 1}          │
│ Dee     │     3 │     4 │ {'label': Knows, 'rowid': 2}          │
└─────────┴───────┴───────┴───────────────────────────────────────┘
```

Ana and Ben are reached against the direction of their edge, so `src` and `dst` are not `a` and `b` there. A filter such as `WHERE k.src = 1` tests the stored value and keeps the matches in both directions. To know which way an edge was traversed, test `a IS SOURCE OF k` (see [Element predicates](#element-predicates)).

## Filtering on the whole pattern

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

In a path search, such a `WHERE` can also limit where the search starts, see [Filtering the endpoints of a path](path_finding.md#filtering-the-endpoints-of-a-path).

## Element predicates

Five predicates test a vertex or edge variable of the `MATCH`. They return a `BOOLEAN` and can be used in `COLUMNS`, in `WHERE` and in an element-local `WHERE`, and each can be negated with `NOT`:

| Predicate | True when |
|-----------|-----------|
| `v IS [NOT] SOURCE OF e` | the vertex `v` is the source of the edge `e` |
| `v IS [NOT] DESTINATION OF e` | the vertex `v` is the destination of the edge `e` |
| `x IS [NOT] LABELED A` | the element `x` has label `A`, or one of several labels (see below) |
| `e IS [NOT] DIRECTED` | the edge `e` is directed, which in DuckPGQ every edge is |
| `PROPERTY_EXISTS(x, name)` | the table of the element `x` has a property called `name` |

`IS SOURCE OF` and `IS DESTINATION OF` tell in which direction an any-directed edge `-[k]-` was matched. With the `school` graph from [Element syntax](#element-syntax), the students Cas knows or is known by:

```sql
FROM GRAPH_TABLE (school
  MATCH (a:Student WHERE a.name = 'Cas')-[k:Knows]-(b:Student)
  COLUMNS (b.name, a IS SOURCE OF k AS outgoing, a IS DESTINATION OF k AS incoming)
)
ORDER BY name;
```

```sql { .yaml .no-copy }
┌─────────┬──────────┬──────────┐
│  name   │ outgoing │ incoming │
│ varchar │ boolean  │ boolean  │
├─────────┼──────────┼──────────┤
│ Ana     │ false    │ true     │
│ Ben     │ false    │ true     │
│ Dee     │ true     │ false    │
└─────────┴──────────┴──────────┘
```

In `WHERE`, the predicate keeps only the matches in one direction, here the students who know Cas:

```sql
FROM GRAPH_TABLE (school
  MATCH (a:Student WHERE a.name = 'Cas')-[k:Knows]-(b:Student)
  WHERE b IS SOURCE OF k
  COLUMNS (b.name)
);
```

```sql { .yaml .no-copy }
┌─────────┐
│  name   │
│ varchar │
├─────────┤
│ Ana     │
│ Ben     │
└─────────┘
```

`IS LABELED` and `PROPERTY_EXISTS` are most useful with a label disjunction, where an element can come from several tables. A `COLUMNS` entry without `AS` is named the way the predicate is written:

```sql
FROM GRAPH_TABLE (school
  MATCH (a:Student WHERE a.name = 'Ana')-[e:Knows|StudyAt]->(x:Student|University)
  COLUMNS (x.name, x IS LABELED University, e IS DIRECTED, property_exists(e, since))
)
ORDER BY name;
```

```sql { .yaml .no-copy }
┌─────────┬─────────────────────────┬───────────────┬───────────────────────────┐
│  name   │ x IS LABELED University │ e IS DIRECTED │ property_exists(e, since) │
│ varchar │         boolean         │    boolean    │          boolean          │
├─────────┼─────────────────────────┼───────────────┼───────────────────────────┤
│ Ben     │ false                   │ true          │ true                      │
│ Cas     │ false                   │ true          │ true                      │
│ UvA     │ true                    │ true          │ false                     │
└─────────┴─────────────────────────┴───────────────┴───────────────────────────┘
```

A few rules:

- `IS LABELED` with a sublabel (see [Inheritance](property_graph.md#inheritance)) is true only for the rows that have that sublabel. A label the property graph does not have is an error: `Binder Error: IS LABELED Teacher: the label Teacher is not registered in property graph school`.
- `PROPERTY_EXISTS` checks the name of the property as the property graph exports it, also when it was renamed with `PROPERTIES (... AS ...)`. Its second argument is a name, not a string.
- On the unmatched side of an optional edge (`->?`), every predicate on that edge or the vertex after it is `NULL`.
- The operands must be element variables of the `MATCH`, of the right kind: `k IS SOURCE OF a` with an edge `k` fails with `Binder Error: IS SOURCE OF: k is an edge variable, a vertex variable is required`.
- The variable of a quantified edge (`-[k:Knows]->{1,2}`) is bound to a list of edges and cannot be tested, except inside that edge's own `WHERE`.
- Only a label name or a disjunction of names, such as `x IS LABELED Student|University`, can follow `IS LABELED`. The short form `x : A` is not supported in an expression and gives a parser error; write `x IS LABELED A`.

## Same and different elements

Two variables of a pattern can be bound to the same vertex or edge. Two predicates test for that:

- `SAME(a, b, ...)` is true when all its variables are bound to the same element.
- `ALL_DIFFERENT(a, b, ...)` is true when no two of its variables are bound to the same element.

Both return a `BOOLEAN` and can be used in `COLUMNS`, in `WHERE` and in an element-local `WHERE`, also inside `AND`, `OR` and `NOT`. With the `school` graph from [Element syntax](#element-syntax), the following query looks for students who know the same people as Ana. The pattern also finds Ana herself, as `SAME` shows:

```sql
FROM GRAPH_TABLE (school
  MATCH (a:Student WHERE a.name = 'Ana')-[:Knows]->(b:Student)<-[:Knows]-(c:Student)
  COLUMNS (b.name AS friend, c.name AS also_known_by, SAME(a, c) AS same_student)
)
ORDER BY ALL;
```

```sql { .yaml .no-copy }
┌─────────┬───────────────┬──────────────┐
│ friend  │ also_known_by │ same_student │
│ varchar │    varchar    │   boolean    │
├─────────┼───────────────┼──────────────┤
│ Ben     │ Ana           │ true         │
│ Cas     │ Ana           │ true         │
│ Cas     │ Ben           │ false        │
└─────────┴───────────────┴──────────────┘
```

`ALL_DIFFERENT` keeps only the matches with three different students:

```sql
FROM GRAPH_TABLE (school
  MATCH (a:Student WHERE a.name = 'Ana')-[:Knows]->(b:Student)<-[:Knows]-(c:Student)
  WHERE ALL_DIFFERENT(a, b, c)
  COLUMNS (b.name AS friend, c.name AS also_known_by)
);
```

```sql { .yaml .no-copy }
┌─────────┬───────────────┐
│ friend  │ also_known_by │
│ varchar │    varchar    │
├─────────┼───────────────┤
│ Cas     │ Ben           │
└─────────┴───────────────┘
```

The predicates compare which element a variable is bound to, not its values: two rows with equal values are different elements, although `a = b` is true for them. Elements of different element tables are never the same. This also holds for one table that is listed twice in the property graph under different labels.

The limits:

- There must be at least two operands, and all of them must be vertex variables or all of them edge variables. A property is not accepted: `SAME(a.id, b.id)` fails with `Binder Error: SAME: the operand a.id is not an element variable`.
- The variable of a quantified edge (`-[k:Knows]->{1,2}`) cannot be compared with other elements, since it is bound to a list of edges. The vertices at its two ends can.
- The variables of an optional edge (`->?`) and of the vertex after it are not accepted, since they may be bound to nothing.
- Inside a `GRAPH_TABLE`, the predicates take precedence over a macro or function of your own named `same` or `all_different`.

## Longer and multiple patterns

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

## The COLUMNS clause

`COLUMNS` selects the columns returned by the `GRAPH_TABLE` and accepts any expression over the pattern variables, including aliases (`b.firstName AS friend`) and stars (`b.*`).

A star selects the properties of the elements it covers. A star over an element without properties, such as an edge table declared with `NO PROPERTIES`, selects nothing, and a `COLUMNS` that is left without columns fails with `Binder Error: COLUMNS selects no column: the elements its stars cover export no properties`.

The `COLUMNS` clause is optional. Without it, the columns of every named vertex in the pattern are returned. Duplicate column names get a suffix, for example `firstName` and `firstName_1`.

A property that has been given a name of its own in the property graph (`PROPERTIES (name AS uni_name)`) is referred to by that name, and a property without its element variable (`uni_name` instead of `u.uni_name`) is accepted when only one element of the pattern has it. See [Properties](property_graph.md#properties).

### Whole elements

A vertex or edge variable on its own stands for the whole element: a `STRUCT` with every column of the element's table, named after the variable or its alias. With the `school` graph from [Element syntax](#element-syntax):

```sql
FROM GRAPH_TABLE (school
  MATCH (a:Student WHERE a.name = 'Ana')-[k:Knows]->(b:Student)
  COLUMNS (b, k AS edge)
)
ORDER BY b.name;
```

```sql { .yaml .no-copy }
┌───────────────────────────────────┬───────────────────────────────────────────────┐
│                 b                 │                     edge                      │
│ struct(id bigint, "name" varchar) │ struct(src bigint, dst bigint, since integer) │
├───────────────────────────────────┼───────────────────────────────────────────────┤
│ {'id': 2, 'name': Ben}            │ {'src': 1, 'dst': 2, 'since': 2019}           │
│ {'id': 3, 'name': Cas}            │ {'src': 1, 'dst': 3, 'since': 2020}           │
└───────────────────────────────────┴───────────────────────────────────────────────┘
```

The variable means the element wherever it occurs in the `MATCH`: in `COLUMNS`, inside functions and aggregates, and in the `WHERE` after the pattern or inside an element, so `WHERE a <> b` compares two whole vertices. This holds also when a table of the pattern has a column with the same name as the variable; that column is then written with its own element variable. Here the edge table `likes` has columns `a` and `b`:

```sql
CREATE TABLE Thing (name VARCHAR PRIMARY KEY, x INTEGER);
CREATE TABLE likes (src VARCHAR, dst VARCHAR, a VARCHAR, b VARCHAR);
INSERT INTO Thing VALUES ('p', 1), ('q', 2);
INSERT INTO likes VALUES ('p', 'q', 'p', 'q');
CREATE PROPERTY GRAPH things
VERTEX TABLES (Thing)
EDGE TABLES (likes SOURCE KEY (src) REFERENCES Thing (name)
                   DESTINATION KEY (dst) REFERENCES Thing (name) LABEL likes);

FROM GRAPH_TABLE (things
  MATCH (a:Thing)-[l:likes]->(b:Thing)
  COLUMNS (a, b, l.a)
);
```

```sql { .yaml .no-copy }
┌───────────────────────────────────┬───────────────────────────────────┬─────────┐
│                 a                 │                 b                 │   a_1   │
│ struct("name" varchar, x integer) │ struct("name" varchar, x integer) │ varchar │
├───────────────────────────────────┼───────────────────────────────────┼─────────┤
│ {'name': p, 'x': 1}               │ {'name': q, 'x': 2}               │ p       │
└───────────────────────────────────┴───────────────────────────────────┴─────────┘
```

The limits:

- The variable of a quantified edge (`-[k:Knows]->{1,2}`) cannot be returned as a whole; `COLUMNS (k)` fails with `Referenced column "k" not found`. This does not apply to `{0,1}` and `{0,0}`, whose edge can be returned as a whole, with `NULL` fields on a path of length 0. Inside the edge's own `WHERE`, `k` stands for the one edge being tested.
- A path variable with the same name as an element variable means the path.
- Inside a lambda, a parameter with the same name as an element variable hides the element.
- On the unmatched side of an optional edge the element is a struct whose fields are all `NULL`, not `NULL` itself (see [Optional edges](#optional-edges)).

## Optional edges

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

An element-local `WHERE` in the optional part restricts what is matched without removing rows: with `->?(u:University WHERE u.name = 'UvA')`, Ben is still returned, with `NULL` as university. The `WHERE` after the pattern filters the result as usual, so `WHERE u.id IS NULL` returns only the students without a university. Test a property rather than the whole element: for a student without a university, `u` on its own is `{'id': NULL, 'name': NULL}`, which is not `NULL`.

The limits of optional edges:

- The optional edge must be the last edge of its path pattern. Several optional edges from one vertex are written as separate patterns: `MATCH (s:Student)-[sa:StudyAt]->?(u:University), (s:Student)-[w:WorksAt]->?(c:Company)`.
- The variables of the optional edge and of the vertex after it cannot occur anywhere else in the `MATCH`.
- An optional edge cannot be part of a path that has a path variable (`p = ...`).

`?` makes an edge optional only when it follows the edge directly; the quantifier `{0,1}` is not optional in this sense: it keeps no rows without an edge, but adds a row where the vertex after the edge is the vertex before it (see [Quantifiers](path_finding.md#quantifiers)). `OPTIONAL MATCH` is not supported.
