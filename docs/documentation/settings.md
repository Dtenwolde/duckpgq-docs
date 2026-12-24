# Settings

DuckPGQ adds the following settings to DuckDB. They control optimizations in the query plans for SQL/PGQ queries and are all enabled by default. You normally do not need to change them, but disabling one can help to narrow down a performance problem or a bug.

| Setting | Default | Description |
|---------|---------|-------------|
| `duckpgq_factorized_joins` | `true` | Pre-aggregate join sides that are only counted or summed above the join, so that path counts become degree products instead of enumerating every path. |
| `duckpgq_factorized_join_operator` | `true` | Use the `FACTORIZED_GROUP_JOIN` operator when both sides of a join are only counted or summed, instead of separate `GROUP BY` aggregates and a hash join. |
| `duckpgq_factorized_join_directory` | `true` | Let `FACTORIZED_GROUP_JOIN` count into a dense array indexed by the key when the key bounds are known, instead of a hash table. |
| `duckpgq_vertex_join_elimination` | `true` | Leave vertex tables out of the `MATCH` translation when the query only uses their key, joining the incident edge tables to each other instead. |

For example, to disable vertex join elimination:

```sql
SET duckpgq_vertex_join_elimination = false;
```

To list the settings and their current values:

```sql
SELECT name, value, description
FROM duckdb_settings()
WHERE name LIKE 'duckpgq%';
```

Vertex join elimination relies on every edge referencing an existing vertex. This is checked when the property graph is created (see [Edges must reference existing vertices](property_graph.md#edges-must-reference-existing-vertices)), but not for rows modified afterwards.

Vertex join elimination also needs the referenced key of the vertex table to be declared unique, with a `PRIMARY KEY` or `UNIQUE` constraint; uniqueness of the data alone is not enough. Tables created with `CREATE TABLE ... AS` have no constraints, so their vertex joins are kept. The constraint can be added after the property graph exists, for example:

```sql
ALTER TABLE Person ADD PRIMARY KEY (id);
```

The factorized joins apply to inner joins and to `LEFT` and `RIGHT` joins, for example a count over a `GRAPH_TABLE` that is left-joined to another table; `FULL OUTER` joins are not factorized.

A join with one `<>` condition beside its `=` conditions, such as `WHERE a.id <> c.id` on a two-hop pattern, is factorized for an ungrouped `count(*)`, `count(x)` or `sum(x)` of an integer column. The result is computed as the count without the `<>` minus the count with `=` in its place, so the paths are still not enumerated one by one:

```sql
CREATE TABLE Person (id BIGINT PRIMARY KEY);
INSERT INTO Person SELECT range FROM range(100);
CREATE TABLE Knows AS SELECT range % 100 AS src, (range * 7919) % 100 AS dst FROM range(10000);
CREATE PROPERTY GRAPH social
  VERTEX TABLES (Person)
  EDGE TABLES (Knows SOURCE KEY (src) REFERENCES Person (id)
                     DESTINATION KEY (dst) REFERENCES Person (id));

FROM GRAPH_TABLE (social
  MATCH (a:Person)-[k1:Knows]->(b:Person)-[k2:Knows]->(c:Person)
  WHERE a.id <> c.id
  COLUMNS (b.id)
) SELECT count(*);
```

```
┌──────────────┐
│ count_star() │
│    int64     │
├──────────────┤
│       800000 │
└──────────────┘
```

`EXPLAIN` then shows two `FACTORIZED_GROUP_JOIN`s under a cross product instead of a hash join. This is done only when the join is estimated to produce more rows than the two counts read, and not for `min`, `max`, a sum of floating-point values, an aggregate with `GROUP BY`, or a join with more than one `<>` condition; those still enumerate the joined rows.

A join is not factorized either when the aggregate above it, or a projection or filter between the two, contains a volatile function such as `nextval` or `random()`. Such a function runs once per joined row, as it does with `duckpgq_factorized_joins = false`. For example, a sequence used over a join of 100,000 rows counts to 100,000:

```sql
CREATE TABLE t AS SELECT range % 10 AS k FROM range(1000);
CREATE SEQUENCE seq;
SELECT max(n) FROM (SELECT nextval('seq') AS n FROM t t1 JOIN t t2 ON t1.k = t2.k);
```

```
┌────────┐
│ max(n) │
│ int64  │
├────────┤
│ 100000 │
└────────┘
```

## Memory

The graph structure that DuckPGQ builds for path-finding (for quantified edges and `ANY SHORTEST`) and the working memory and results of the path-finding functions and of the graph functions (`pagerank`, `personalized_pagerank`, `hits`, `weakly_connected_component`, `strongly_connected_component`, `local_clustering_coefficient`, `triangle_count`, `dijkstra`, `bellman_ford`, `astar`, `k_hop_neighborhood`, `graph_coloring`, `label_propagation`, `leiden` and `k_core`) count against DuckDB's `memory_limit` and show up in `duckdb_memory()` under the tag `EXTENSION`. A query that needs more fails with an `Out of Memory Error: failed to reserve memory` instead of exceeding the limit, and the memory is released when the query ends, also when it fails. `strongly_connected_component` needs roughly 24 bytes per vertex for its working arrays, plus up to as much again for its search stacks on a graph with long paths, on top of the graph structure itself.

## Time limits and cancelling

Path-finding (quantified edges, `ANY SHORTEST` and the path-finding functions) and the graph functions `pagerank`, `personalized_pagerank`, `hits`, `weakly_connected_component`, `strongly_connected_component`, `local_clustering_coefficient`, `triangle_count`, `dijkstra`, `bellman_ford`, `astar`, `k_hop_neighborhood`, `leiden` and `k_core` can be cancelled while they run, for example with Ctrl+C in the DuckDB CLI or with `interrupt()` in a client API. They also stop at DuckDB's `max_execution_time` (in milliseconds). Each search notices the cancel or the deadline within a short amount of work, not instantly.

For example, a shortest path along a line of 100,000 stops takes 99,999 steps, which does not fit in one second:

```sql
CREATE TABLE Stop AS SELECT range AS id FROM range(100000);
CREATE TABLE Link AS SELECT id AS src, id + 1 AS dst FROM Stop WHERE id < 99999;
CREATE PROPERTY GRAPH line
  VERTEX TABLES (Stop)
  EDGE TABLES (Link SOURCE KEY (src) REFERENCES Stop (id)
                    DESTINATION KEY (dst) REFERENCES Stop (id));

SET max_execution_time = 1000;

FROM GRAPH_TABLE (line
  MATCH p = ANY SHORTEST (a:Stop WHERE a.id = 0)-[l:Link]->*(b:Stop WHERE b.id = 99999)
  COLUMNS (path_length(p) AS hops)
);
```

```
INTERRUPT Error: Query exceeded maximum execution time
```

`RESET max_execution_time;` removes the limit again.

## Grammar

The SQL/PGQ syntax is enabled with DuckDB's `active_grammar_extensions` setting:

```sql
SET active_grammar_extensions = ['duckpgq'];
```

See [Loading DuckPGQ](loading.md#activating-the-sqlpgq-syntax) for details.
