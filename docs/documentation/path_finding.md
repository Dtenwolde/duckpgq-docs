# Path-Finding

SQL/PGQ has a concise syntax for path-finding within a query. This enables us to find the shortest path length between any pairs of nodes in the graph.

DuckPGQ supports finding `ANY SHORTEST` path between nodes, which is non-deterministic: when several shortest paths exist, any one of them is returned. To find the path with the lowest total of an edge weight instead of the fewest edges, see [Cheapest paths](#cheapest-paths).

The examples use the `snb` property graph created in [SQL/PGQ](sql_pgq.md#creating-the-property-graph). To query the shortest path length between Jan and the first five persons sorted alphabetically, use the following query:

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

## Quantifiers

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

The bounds `n` and `m` are unsigned integer literals. A decimal or float bound such as `{1.5}` is rejected with an error that quotes it, for example `Parser Error: Quantifier bound must be an unsigned integer, got 1.5`.

Quantifiers can be used on edges with any direction, for example `-[k:Knows]-*` to search the graph as undirected.

A lower bound of 0 also matches the source vertex itself as a path of length 0, and `{0,0}` matches only that: the vertices on both sides are the same, and the path has length 0 and no edges. The `?` after an edge is not a quantifier but makes the edge [optional](pattern_matching.md#optional-edges).

`{0,1}` (also written `{,1}`) matches the edge taken once or not at all, so it returns the rows of the edge and, for each source vertex, the row where the vertex after the edge is the source vertex itself. In that zero-length row the edge variable and its properties are `NULL`; the same holds for the edge variable of `{0,0}`. With the `school` graph from [Element syntax](pattern_matching.md#element-syntax):

```sql
FROM GRAPH_TABLE (school
    MATCH (a:Student WHERE a.name = 'Ana')-[k:Knows]->{0,1}(b:Student)
    COLUMNS (b.name, k.since)
  )
ORDER BY name;
```

```sql { .yaml .no-copy }
┌─────────┬───────┐
│  name   │ since │
│ varchar │ int32 │
├─────────┼───────┤
│ Ana     │  NULL │
│ Ben     │  2019 │
│ Cas     │  2020 │
└─────────┴───────┘
```

The zero-length row needs the vertices on both sides of the edge to be in the same table. `(a:Student)-[s:StudyAt]->{0,1}(x:Student|University)` returns each student's university and the student itself. A vertex without a label next to a `{0,1}` edge gets its table from the edge alone, so `(a:Student)-[s:StudyAt]->{0,1}(x)` binds `x` to `University` and has no zero-length rows. With `ANY SHORTEST`, the zero-length row has `path_length(p)` 0, also for a vertex with an edge to itself. A pattern can have at most ten `{0,1}` edges; with label disjunctions, fewer.

With an upper bound above 1, or none, DuckPGQ returns one row for each pair of matched source and destination vertices. With `ANY SHORTEST`, the path returned is the shortest walk whose length lies within the bounds; vertices and edges may repeat on it, so a vertex can reach itself through a cycle. With the `school` graph from [Element syntax](pattern_matching.md#element-syntax), Ana knows Cas directly, but with `{2,3}` the path through Ben is returned:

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

The two vertices of a quantified edge can have the same variable, `(a)-[t]->{1,5}(a)` or `(a)-[t]->+(a)`: such a pattern finds the vertices that reach themselves, that is, that lie on a cycle. It returns the same rows as `(a)-[t]->{1,5}(b) WHERE a.id = b.id`, without the extra variable. In a graph of money transfers where Ana, Ben and Cas pass money around in a circle and Cas also pays Dee:

```sql
CREATE TABLE Account (id BIGINT PRIMARY KEY, name VARCHAR);
CREATE TABLE transfer (src BIGINT, dst BIGINT);
INSERT INTO Account VALUES (1, 'Ana'), (2, 'Ben'), (3, 'Cas'), (4, 'Dee');
INSERT INTO transfer VALUES (1, 2), (2, 3), (3, 1), (3, 4);

CREATE PROPERTY GRAPH bank
VERTEX TABLES (Account)
EDGE TABLES (
  transfer SOURCE KEY (src) REFERENCES Account (id)
           DESTINATION KEY (dst) REFERENCES Account (id)
           LABEL Transfer
);

FROM GRAPH_TABLE (bank
    MATCH p = ANY SHORTEST (a:Account)-[t:Transfer]->+(a)
    COLUMNS (a.name, path_length(p) AS length, vertices(p))
  )
ORDER BY name;
```

```sql { .yaml .no-copy }
┌─────────┬────────┬──────────────┐
│  name   │ length │ vertices(p)  │
│ varchar │ int64  │   int64[]    │
├─────────┼────────┼──────────────┤
│ Ana     │      3 │ [0, 1, 2, 0] │
│ Ben     │      3 │ [1, 2, 0, 1] │
│ Cas     │      3 │ [2, 0, 1, 2] │
└─────────┴────────┴──────────────┘
```

The path starts and ends at the same vertex. Dee is on no cycle and is not returned. With `{1,2}` instead of `+` the query returns no rows, since the cycle is three transfers long.

Over an edge table without rows, in any direction and also between two vertex tables, a quantified edge with a lower bound of 1 or more matches nothing, and one with a lower bound of 0 matches each vertex to itself. With the `roads` graph from [Graph Functions](graph_functions.md#vertex-and-edge-tables), whose `Road` table is empty:

```sql
FROM GRAPH_TABLE (roads
    MATCH p = ANY SHORTEST (a:City)-[r:Road]-{0,3}(b:City)
    COLUMNS (a.name AS from_city, b.name AS to_city, path_length(p) AS hops)
  )
ORDER BY from_city;
```

```sql { .yaml .no-copy }
┌───────────┬───────────┬───────┐
│ from_city │  to_city  │ hops  │
│  varchar  │  varchar  │ int64 │
├───────────┼───────────┼───────┤
│ Amsterdam │ Amsterdam │     0 │
│ Delft     │ Delft     │     0 │
│ Leiden    │ Leiden    │     0 │
└───────────┴───────────┴───────┘
```

With `{1,3}` the same query returns no rows.

The limits of quantified edges:

- A label disjunction (`-[e:A|B]->*`) and the both-directions edge `<-[]->` cannot be quantified.
- With `ANY SHORTEST`, a pattern with two quantified edges returns one row per intermediate vertex rather than one per pair of endpoints.

A quantifier with an upper bound can also be used without `ANY SHORTEST`. A quantifier without an upper bound (`*`, `+`, `{n,}`) requires `ANY SHORTEST`, or `ANY CHEAPEST` for `*` (see [Cheapest paths](#cheapest-paths)), since otherwise the number of results could be infinite.

## Filtering the endpoints of a path

On a large graph, a path search is fast when it starts from a few vertices and slow when it starts from all of them. A filter on the vertices next to the quantified edge limits the search, whether it is written inside the element or in the `WHERE` after the pattern. The filter can be a comparison, a list or a subquery, and it can use query parameters. With the `school` graph from [Element syntax](pattern_matching.md#element-syntax), the paths that start at an invited student and do not end at Cas:

```sql
CREATE TABLE invited (student_id BIGINT);
INSERT INTO invited VALUES (1), (2);

FROM GRAPH_TABLE (school
    MATCH p = ANY SHORTEST (a:Student)-[k:Knows]->+(b:Student)
    WHERE a.id IN (SELECT student_id FROM invited) AND b.name <> 'Cas'
    COLUMNS (a.name AS from_name, b.name AS to_name, path_length(p) AS length)
  )
ORDER BY from_name, to_name;
```

```sql { .yaml .no-copy }
┌───────────┬─────────┬────────┐
│ from_name │ to_name │ length │
│  varchar  │ varchar │ int64  │
├───────────┼─────────┼────────┤
│ Ana       │ Ben     │      1 │
│ Ana       │ Dee     │      2 │
│ Ben       │ Dee     │      2 │
└───────────┴─────────┴────────┘
```

Each condition of an `AND` is considered on its own. In a pattern with a path variable, the following filters give the correct result but do not limit the search, so the query can take minutes on a graph with tens of thousands of vertices if nothing else limits it:

- A filter outside the `GRAPH_TABLE`. Move it into the pattern.
- A subquery after the pattern that refers to the vertex, such as `WHERE EXISTS (SELECT 1 FROM invited i WHERE i.student_id = a.id)`. Write it with `IN`, as above, or move it inside the element.
- A condition after the pattern that also refers to another element, such as `a.id = 1 OR c.name = 'UvA'` where `c` is not next to the quantified edge.
- A condition after the pattern that calls a macro you created, a function such as `random()` or `nextval()`, or a window function.
- A filter on a vertex that is not next to the quantified edge, such as `a` in `(a)-[k]->(b)-[r]->{1,2}(c)`, also when it is inside the element.

## Cheapest paths

`ANY SHORTEST` counts edges. To search by a weight on the edges instead, such as a distance or a travel time, give the quantified edge a `COST` and use the search prefix `ANY CHEAPEST`. Per pair of endpoints it keeps the walk whose edges have the lowest total cost, and `path_cost(<path variable>)` in `COLUMNS` returns that total. `ANY CHEAPEST` and `COST` are a DuckPGQ extension; they are not in the SQL/PGQ standard.

The `COST` comes last in the edge, after its label and its `WHERE`. With the road graph of [Graph Functions](graph_functions.md#strongly-connected-component), the distance by road from Amsterdam to every city it can reach:

```sql
FROM GRAPH_TABLE (roads
    MATCH p = ANY CHEAPEST (a:City WHERE a.name = 'Amsterdam')-[r:Road COST r.km]->*(b:City)
    COLUMNS (b.name, path_cost(p) AS km)
  )
ORDER BY km, name;
```

```sql { .yaml .no-copy }
┌───────────┬───────┐
│   name    │  km   │
│  varchar  │ int64 │
├───────────┼───────┤
│ Amsterdam │     0 │
│ Utrecht   │    45 │
│ Arnhem    │   110 │
│ Zwolle    │   110 │
│ Groningen │   215 │
└───────────┴───────┘
```

Arnhem is 110 km away through Utrecht (45 + 65), not 180 km through Zwolle. A city reaches itself at cost 0. These are the distances that the [`dijkstra`](graph_functions.md#weighted-shortest-paths-dijkstra) function returns, but here the source is chosen with a `WHERE` and the result can be combined with the rest of the pattern.

The `COST` can be any numeric expression over the properties of its edge. An integer `COST` gives a `BIGINT` cost, any other number a `DOUBLE`. A `WHERE` in the edge restricts the edges that the walk may use. The travel time in hours at 60 km/h, over roads shorter than 100 km:

```sql
FROM GRAPH_TABLE (roads
    MATCH p = ANY CHEAPEST (a:City WHERE a.name = 'Amsterdam')-[r:Road WHERE r.km < 100 COST r.km / 60]->*(b:City)
    COLUMNS (b.name, round(path_cost(p), 2) AS hours)
  )
ORDER BY hours, name;
```

```sql { .yaml .no-copy }
┌───────────┬────────┐
│   name    │ hours  │
│  varchar  │ double │
├───────────┼────────┤
│ Amsterdam │    0.0 │
│ Utrecht   │   0.75 │
│ Arnhem    │   1.83 │
└───────────┴────────┘
```

An edge whose cost is `NULL` is not used. A negative cost is an error, `Invalid Input Error: ANY CHEAPEST requires non-negative edge costs, found the cost -5`, and so is a total cost that does not fit in a `BIGINT`. For weights of any sign, use the [`bellman_ford`](graph_functions.md#weighted-shortest-paths-with-negative-weights-bellman-ford) function. Without a path variable, the pattern returns the pairs that some walk connects.

The limits of `ANY CHEAPEST`:

- `ANY CHEAPEST` needs a `COST`, and a `COST` needs `ANY CHEAPEST`; either one alone is a `Parser Error`. `path_cost(p)` of a path that is not `ANY CHEAPEST` is a `Binder Error`.
- The pattern is a single directed edge (`->` or `<-`) quantified with `*` (or `{0,}`) between two vertex patterns, over an edge table whose source and destination are the same vertex table. Other quantifiers, an undirected edge and longer patterns give a `Not implemented Error`, for example `ANY CHEAPEST supports only the quantifier * on the edge with a COST`.
- The `COST` can only refer to the properties of its own edge, and cannot contain an aggregate, a window function or a subquery.
- Only the cost of the path is returned. `path_length`, `vertices`, `edges` and `element_id` of an `ANY CHEAPEST` path give `Not implemented Error: path_length(p) of the ANY CHEAPEST path p is not supported; path_cost(p) gives its cost`. To get the cheapest path itself between two nodes, use [`astar`](graph_functions.md#cheapest-path-between-two-nodes-a).
- The search is slow when one source has many targets on a large graph. For the distances from one source to every node, `dijkstra` is much faster.

## Path modes and search prefixes

The parser accepts the full set of SQL/PGQ search prefixes and path modes, but only the following are implemented:

| Syntax | Supported |
|--------|-----------|
| `ANY SHORTEST` | Yes |
| `ANY CHEAPEST` (a DuckPGQ extension, see [Cheapest paths](#cheapest-paths)) | Yes |
| `WALK` (the default path mode) | Yes |
| `ALL SHORTEST` | Not yet |
| `SHORTEST k` | Not yet |
| `TRAIL`, `SIMPLE`, `ACYCLIC` | Not yet |

Using a prefix or path mode that is not implemented yet results in a `Not implemented Error`.

## Retrieving the path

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

These functions can also be used inside an expression of `COLUMNS`: in arithmetic, a cast, a `CASE`, list indexing or as the argument of another function. Two calls on the same path variable still run a single search. With the `school` graph from [Element syntax](pattern_matching.md#element-syntax), the query below labels each contact of Ana as direct or indirect, returns the `rowid` of the vertex before the last one on the path, and computes a cost of 10 per edge:

```sql
FROM GRAPH_TABLE (school
    MATCH p = ANY SHORTEST (a:Student WHERE a.name = 'Ana')-[k:Knows]->+(b:Student)
    COLUMNS (b.name,
             CASE WHEN path_length(p) = 1 THEN 'direct' ELSE 'indirect' END AS contact,
             vertices(p)[-2] AS via,
             len(edges(p)) * 10 AS cost)
  )
ORDER BY name;
```

```sql { .yaml .no-copy }
┌─────────┬──────────┬───────┬───────┐
│  name   │ contact  │  via  │ cost  │
│ varchar │ varchar  │ int64 │ int64 │
├─────────┼──────────┼───────┼───────┤
│ Ben     │ direct   │     0 │    10 │
│ Cas     │ direct   │     0 │    10 │
│ Dee     │ indirect │     2 │    20 │
└─────────┴──────────┴───────┴───────┘
```

A column without `AS` is named after the expression as written, for example `(path_length(p) * 2)`.

The path functions can only be used in `COLUMNS`, not in the `WHERE` of the pattern or of an element. There, `path_length(p)` fails with `Binder Error: path_length(p) can only be used in the COLUMNS clause of GRAPH_TABLE`, and `vertices(p)`, `edges(p)` and `element_id(p)` fail with, for example, `Not implemented Error: vertices(p) of the path variable p is only supported in the COLUMNS clause`. To filter on the path, return it as a column and filter outside the `GRAPH_TABLE`:

```sql
FROM GRAPH_TABLE (school
    MATCH p = ANY SHORTEST (a:Student WHERE a.name = 'Ana')-[k:Knows]->+(b:Student)
    COLUMNS (b.name, path_length(p) AS length)
  )
WHERE length < 2
ORDER BY name;
```

```sql { .yaml .no-copy }
┌─────────┬────────┐
│  name   │ length │
│ varchar │ int64  │
├─────────┼────────┤
│ Ben     │      1 │
│ Cas     │      1 │
└─────────┴────────┘
```

To turn the `rowid`'s back into rows, `unnest` the list and join it with the vertex or edge table on `rowid`. See the *Shortest Route Between Airports* example on the [home page](../index.md).
