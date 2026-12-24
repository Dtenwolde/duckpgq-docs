# Graph Functions

DuckPGQ provides a range of graph algorithms that allow you to conveniently analyze your data directly within DuckDB.

**Supported algorithms:**

- Local Clustering Coefficient
- Triangle Count
- Weakly Connected Component
- Strongly Connected Component
- Weighted shortest paths from one source (Dijkstra)
- Weighted shortest paths from one source with negative weights (Bellman-Ford)
- Cheapest path between two nodes, guided by coordinates (A*)
- K-hop neighborhood (ego network) of one source
- Graph Coloring
- Community detection by label propagation
- K-core decomposition (core number of each node)
- PageRank
- Personalized PageRank from one source
- Hub and authority scores (HITS)
- Community detection (Leiden)

On this page, we will use the `Person` and `Person_knows_Person` tables from the **LDBC Social Network Benchmark (SNB)** dataset. These tables represent individuals and their relationships within the network.

The graph functions are regular table functions, so calling them does not require the SQL/PGQ grammar. Creating the property graph does, so activate the grammar first (see [Loading DuckPGQ](loading.md)).

```sql
-- Load DuckPGQ and activate the SQL/PGQ syntax
LOAD duckpgq;
SET active_grammar_extensions = ['duckpgq'];

-- Create the Person table
CREATE TABLE Person AS 
SELECT * FROM 'https://gist.githubusercontent.com/Dtenwolde/2b02aebbed3c9638a06fda8ee0088a36/raw/8c4dc551f7344b12eaff2d1438c9da08649d00ec/person-sf0.003.csv';

-- Create the Person_knows_person table
CREATE TABLE Person_knows_person AS 
SELECT * FROM 'https://gist.githubusercontent.com/Dtenwolde/81c32c9002d4059c2c3073dbca155275/raw/8b440e810a48dcaa08c07086e493ec0e2ec6b3cb/person_knows_person-sf0.003.csv';

-- Create the property graph
CREATE PROPERTY GRAPH snb
  VERTEX TABLES (
    Person
  )
  EDGE TABLES (
    Person_knows_person 
      SOURCE KEY (Person1Id) REFERENCES Person (id)
      DESTINATION KEY (Person2Id) REFERENCES Person (id)
      LABEL Knows
  );
```

## Vertex and edge tables

Each graph function runs on one vertex table, so the edge table has to connect that vertex table to itself: both its `SOURCE KEY` and its `DESTINATION KEY` must reference the vertex table of the `<vertex label>`. An edge table between two different vertex tables is refused when the query is bound, with an error that names the edge table and the end that references another table. For example, in a graph where `StudyAt` goes from `Student` to `University`:

```sql
CREATE TABLE Student (id INTEGER PRIMARY KEY, name VARCHAR);
INSERT INTO Student VALUES (1, 'Ann'), (2, 'Bob'), (3, 'Cy');
CREATE TABLE University (id INTEGER PRIMARY KEY, name VARCHAR);
INSERT INTO University VALUES (1, 'Delft'), (2, 'Leiden');
CREATE TABLE StudyAt (student_id INTEGER, university_id INTEGER);
INSERT INTO StudyAt VALUES (1, 1), (2, 1), (3, 2);

CREATE PROPERTY GRAPH campus
  VERTEX TABLES (Student, University)
  EDGE TABLES (
    StudyAt SOURCE KEY (student_id) REFERENCES Student (id)
            DESTINATION KEY (university_id) REFERENCES University (id)
  );

FROM pagerank('campus', 'Student', 'StudyAt');
```

```text
Binder Error: Edge table StudyAt has destination table University, expected Student
```

With the vertex label `University` the source is the end that does not fit: `weakly_connected_component('campus', 'University', 'StudyAt')` fails with `Edge table StudyAt has source table Student, expected University`. This holds for all functions on this page.

An edge table may be empty. The functions then answer as for a graph of vertices that are not connected: each vertex has the same PageRank, is a weakly and a strongly connected component of its own, has a local clustering coefficient of 0 and a triangle count of 0, gets colour 0 from `graph_coloring`, and has core number 0 from `k_core`. The same holds when every row of the edge table references a vertex that does not exist, since no edge is left to build the graph from:

```sql
CREATE TABLE City (id INTEGER PRIMARY KEY, name VARCHAR);
INSERT INTO City VALUES (1, 'Amsterdam'), (2, 'Delft'), (3, 'Leiden');
CREATE TABLE Road (from_id INTEGER, to_id INTEGER);

CREATE PROPERTY GRAPH roads
  VERTEX TABLES (City)
  EDGE TABLES (
    Road SOURCE KEY (from_id) REFERENCES City (id)
         DESTINATION KEY (to_id) REFERENCES City (id)
  );

FROM pagerank('roads', 'City', 'Road');
```

```sql { .yaml .no-copy }
┌───────┬────────────────────┐
│  id   │      pagerank      │
│ int32 │       double       │
├───────┼────────────────────┤
│     1 │ 0.3333333333333333 │
│     2 │ 0.3333333333333333 │
│     3 │ 0.3333333333333333 │
└───────┴────────────────────┘
```

Rows added to the edge table later are seen by the next call.

## Local Clustering Coefficient

The **Local Clustering Coefficient (LCC)** measures how closely a node's neighbours are connected, forming a local cluster. In this example, we calculate the LCC for each person in the graph.

The query syntax for calculating the local clustering coefficient is as follows:

```sql
SELECT * 
FROM local_clustering_coefficient('<property graph>', '<vertex label>', '<edge label>');
```

- `<property graph>`: The name of the property graph (e.g., `snb`).
- `<vertex label>`: The vertex label representing the nodes (e.g., `Person`).
- `<edge label>`: The edge label representing the relationship (e.g., `Knows`).

The query returns a result with two columns:

1. **the primary key** of the vertex table (in this schema the `id` of the person)
2. **local_clustering_coefficient** for each node (person), representing how interconnected their neighbours are.

The underlying graph is treated as undirected for the purposes of this calculation. A self-loop (an edge from a node to itself) is left out: it does not count as a neighbour of the node nor as a link between two neighbours, so every coefficient is between 0 and 1, as in networkx. A node with fewer than two neighbours gets 0.

Example query:

```sql
SELECT *
FROM local_clustering_coefficient('snb', 'Person', 'Knows');
```

The following example has a triangle of persons 1, 2 and 3, a self-loop on persons 1 and 3, and person 4 joined to person 3:

```sql
CREATE TABLE Person (id INTEGER PRIMARY KEY);
INSERT INTO Person VALUES (1), (2), (3), (4);
CREATE TABLE Knows (src INTEGER, dst INTEGER);
INSERT INTO Knows VALUES (1, 2), (2, 3), (3, 1), (3, 4), (1, 1), (3, 3);

CREATE PROPERTY GRAPH g
  VERTEX TABLES (Person)
  EDGE TABLES (
    Knows SOURCE KEY (src) REFERENCES Person (id)
          DESTINATION KEY (dst) REFERENCES Person (id)
  );

SELECT id, round(local_clustering_coefficient, 4) AS lcc
FROM local_clustering_coefficient('g', 'Person', 'Knows')
ORDER BY id;
```

```text
┌───────┬────────┐
│  id   │  lcc   │
│ int32 │ float  │
├───────┼────────┤
│     1 │    1.0 │
│     2 │    1.0 │
│     3 │ 0.3333 │
│     4 │    0.0 │
└───────┴────────┘
```

Person 3 has the neighbours 1, 2 and 4, of which only 1 and 2 are linked: one link out of three possible ones. Its self-loop is not counted.

## Triangle Count

The `triangle_count` function counts, for each node, the **triangles** it belongs to: the pairs of its neighbours that are also neighbours of each other.

```sql
SELECT *
FROM triangle_count('<property graph>', '<vertex label>', '<edge label>');
```

The query returns the **primary key** of the vertex table and **triangles**, a `BIGINT`. The graph is treated as undirected: the direction of an edge is ignored, an edge that occurs more than once counts once, and an edge from a node to itself is ignored. A node without edges gets 0.

The following example has the triangles Ann–Bob–Cy and Ann–Cy–Di, and Ed, who knows Di and himself:

```sql
CREATE TABLE Person (id INTEGER PRIMARY KEY, name VARCHAR);
INSERT INTO Person VALUES (1, 'Ann'), (2, 'Bob'), (3, 'Cy'), (4, 'Di'), (5, 'Ed'), (6, 'Flo');
CREATE TABLE Knows (src INTEGER, dst INTEGER);
INSERT INTO Knows VALUES (1, 2), (2, 3), (3, 1), (1, 4), (4, 3), (4, 5), (5, 5), (2, 1);

CREATE PROPERTY GRAPH g
  VERTEX TABLES (Person)
  EDGE TABLES (
    Knows SOURCE KEY (src) REFERENCES Person (id)
          DESTINATION KEY (dst) REFERENCES Person (id)
  );

SELECT p.name, t.triangles
FROM triangle_count('g', 'Person', 'Knows') t
JOIN Person p ON p.id = t.id
ORDER BY p.id;
```

```sql { .yaml .no-copy }
┌─────────┬───────────┐
│  name   │ triangles │
│ varchar │   int64   │
├─────────┼───────────┤
│ Ann     │         2 │
│ Bob     │         1 │
│ Cy      │         2 │
│ Di      │         1 │
│ Ed      │         0 │
│ Flo     │         0 │
└─────────┴───────────┘
```

The edge from Bob back to Ann does not add a triangle, nor does Ed's self-loop. Each triangle is counted at its three nodes, so the number of triangles in the whole graph is the sum divided by three:

```sql
SELECT sum(triangles) // 3 AS triangles
FROM triangle_count('g', 'Person', 'Knows');
```

```sql { .yaml .no-copy }
┌───────────┐
│ triangles │
│  int128   │
├───────────┤
│         2 │
└───────────┘
```

## Weakly Connected Component

The **Weakly Connected Component (WCC)** identifies groups of nodes where any two nodes are connected by a path, regardless of edge direction. In this example, we calculate the WCC for each person in the graph.

The query syntax for calculating the weakly connected components is as follows:

```sql
SELECT *
FROM weakly_connected_component('<property graph>', '<vertex label>', '<edge label>');
```

- `<property graph>`: The name of the property graph (e.g., `snb`).
- `<vertex label>`: The vertex label representing the nodes (e.g., `Person`).
- `<edge label>`: The edge label representing the relationships (e.g., `Knows`).

The query returns a result with two columns:

1. **primary key** of the vertex table (the `id` of the person in this schema)
2. **componentId**: an identifier of the connected component (the `rowid` of one of its nodes). Nodes with the same `componentId` are part of the same weakly connected component.

The underlying graph is treated as undirected during the calculation of weakly connected components.

Example query:

```sql
SELECT *
FROM weakly_connected_component('snb', 'Person', 'Knows');
```

Which node of a component gives its `rowid` to `componentId` is not specified, and it can differ between versions of DuckPGQ. Use `componentId` to group or compare nodes within one query, and do not store it as a lasting name for a component. For a name that depends only on the data, take the smallest key in each component:

```sql
CREATE TABLE Station (id INTEGER PRIMARY KEY, name VARCHAR);
INSERT INTO Station VALUES (1, 'Harbour'), (2, 'Market'), (3, 'Museum'), (4, 'Airport'), (5, 'Hotel'), (6, 'Depot');
CREATE TABLE Line (src INTEGER, dst INTEGER);
INSERT INTO Line VALUES (1, 2), (3, 2), (4, 5), (5, 4);

CREATE PROPERTY GRAPH transit
  VERTEX TABLES (Station)
  EDGE TABLES (
    Line SOURCE KEY (src) REFERENCES Station (id)
         DESTINATION KEY (dst) REFERENCES Station (id)
  );

SELECT min(s.id) AS component, list(s.name ORDER BY s.id) AS stations
FROM weakly_connected_component('transit', 'Station', 'Line') w
JOIN Station s ON s.id = w.id
GROUP BY w.componentId
ORDER BY component;
```

```text
┌───────────┬───────────────────────────┐
│ component │         stations          │
│   int32   │         varchar[]         │
├───────────┼───────────────────────────┤
│         1 │ [Harbour, Market, Museum] │
│         4 │ [Airport, Hotel]          │
│         6 │ [Depot]                   │
└───────────┴───────────────────────────┘
```

Harbour and Museum are in one component although neither can reach the other: both have a line to Market, and the direction of a line does not matter. Depot has no lines and is a component of its own.

## Strongly Connected Component

A **Strongly Connected Component (SCC)** is a group of nodes in which every node can reach every other node by following the edges in their direction. The syntax and the result are those of the weakly connected component:

```sql
SELECT *
FROM strongly_connected_component('<property graph>', '<vertex label>', '<edge label>');
```

The query returns the **primary key** of the vertex table and a **componentId**, the lowest `rowid` among the nodes of the component.

The examples of this section and of the Dijkstra, K-hop neighborhood and Graph Coloring sections use a small graph of roads between cities:

```sql
CREATE TABLE City (id BIGINT PRIMARY KEY, name VARCHAR);
CREATE TABLE Road (src BIGINT, dst BIGINT, km INTEGER);
INSERT INTO City VALUES (1, 'Amsterdam'), (2, 'Utrecht'), (3, 'Arnhem'), (4, 'Zwolle'), (5, 'Groningen');
INSERT INTO Road VALUES (1, 2, 45), (2, 3, 65), (1, 4, 110), (4, 3, 70), (3, 1, 100), (4, 5, 105);

CREATE PROPERTY GRAPH roads
VERTEX TABLES (City)
EDGE TABLES (
  Road SOURCE KEY (src) REFERENCES City (id)
       DESTINATION KEY (dst) REFERENCES City (id)
       LABEL Road
);

SELECT c.name, s.componentId
FROM strongly_connected_component('roads', 'City', 'Road') s
JOIN City c ON c.id = s.id
ORDER BY c.id;
```

```sql { .yaml .no-copy }
┌───────────┬─────────────┐
│   name    │ componentId │
│  varchar  │    int64    │
├───────────┼─────────────┤
│ Amsterdam │           0 │
│ Utrecht   │           0 │
│ Arnhem    │           0 │
│ Zwolle    │           0 │
│ Groningen │           4 │
└───────────┴─────────────┘
```

Groningen can be reached, but there is no road back, so it forms a component of its own.

## Weighted shortest paths (Dijkstra)

The `dijkstra` function computes the length of the cheapest path from one source node to every node, where the cost of a path is the sum of the weights of its edges:

```sql
SELECT *
FROM dijkstra('<property graph>', '<vertex label>', '<edge label>', '<weight property>', <source key>);
```

- `<weight property>`: the property of the edge table that holds the weight of an edge (e.g., `km`). It must be numeric.
- `<source key>`: the value of the vertex table's key of the source node (e.g., `1`), not its `rowid`.

The query returns the **primary key** of the vertex table and the **distance** from the source: a `BIGINT` for integer weights, a `DOUBLE` for floating-point and decimal weights. Nodes the source cannot reach get `NULL`, and the source itself `0`. Edges are followed in their direction. The distances from Amsterdam in the road graph above:

```sql
SELECT c.name, d.distance
FROM dijkstra('roads', 'City', 'Road', 'km', 1) d
JOIN City c ON c.id = d.id
ORDER BY d.distance, c.name;
```

```sql { .yaml .no-copy }
┌───────────┬──────────┐
│   name    │ distance │
│  varchar  │  int64   │
├───────────┼──────────┤
│ Amsterdam │        0 │
│ Utrecht   │       45 │
│ Arnhem    │      110 │
│ Zwolle    │      110 │
│ Groningen │      215 │
└───────────┴──────────┘
```

Edges whose weight is `NULL` are left out. A negative weight is an error (`dijkstra requires non-negative edge weights, ...`), as is a source key that matches no node. For graphs with negative weights, use [`bellman_ford`](#weighted-shortest-paths-with-negative-weights-bellman-ford).

Inside a `GRAPH_TABLE`, the same distances are written as `ANY CHEAPEST` with a `COST` on the edge; see [Cheapest paths](path_finding.md#cheapest-paths).

## Weighted shortest paths with negative weights (Bellman-Ford)

The `bellman_ford` function answers the same question as `dijkstra`, the cheapest distance from one source node to every node, but allows edge weights of any sign. Use it when some edges lower the cost of a path, for example the energy an electric vehicle regains going downhill. On graphs without negative weights, `dijkstra` gives the same distances.

```sql
SELECT *
FROM bellman_ford('<property graph>', '<vertex label>', '<edge label>', '<weight property>', <source key>);
```

The arguments and the result are those of `dijkstra`: the **primary key** of the vertex table and the **distance** from the source, a `BIGINT` for integer weights and a `DOUBLE` for floating-point and decimal weights, `NULL` for nodes the source cannot reach. In a network of trails where `kwh` is the energy a trail costs, and going down from the pass to the lake gives back 4 kWh:

```sql
CREATE TABLE Place (id BIGINT PRIMARY KEY, name VARCHAR);
CREATE TABLE Trail (src BIGINT, dst BIGINT, kwh INTEGER);
INSERT INTO Place VALUES (1, 'Valley'), (2, 'Pass'), (3, 'Lake'), (4, 'Village'), (5, 'Summit');
INSERT INTO Trail VALUES (1, 2, 9), (2, 3, -4), (1, 3, 6), (3, 4, 2), (2, 4, -1), (4, 1, 1);

CREATE PROPERTY GRAPH trails
VERTEX TABLES (Place)
EDGE TABLES (
  Trail SOURCE KEY (src) REFERENCES Place (id)
        DESTINATION KEY (dst) REFERENCES Place (id)
);

SELECT p.name, b.distance
FROM bellman_ford('trails', 'Place', 'Trail', 'kwh', 1) b
JOIN Place p ON p.id = b.id
ORDER BY b.distance NULLS LAST, p.name;
```

```sql { .yaml .no-copy }
┌─────────┬──────────┐
│  name   │ distance │
│ varchar │  int64   │
├─────────┼──────────┤
│ Valley  │        0 │
│ Lake    │        5 │
│ Village │        7 │
│ Pass    │        9 │
│ Summit  │     NULL │
└─────────┴──────────┘
```

The Lake is cheaper over the Pass (9 - 4 = 5) than over the direct trail (6). `dijkstra` refuses this graph because of its negative weights.

When the source can reach a cycle whose weights add up to less than zero, no path is the cheapest, since going round the cycle once more always lowers the cost. `bellman_ford` then raises an error instead of returning distances. With a trail back from the Lake to the Pass of 3 kWh, the cycle Pass → Lake → Pass costs -1:

```text
Invalid Input Error: bellman_ford: the source vertex reaches a cycle whose edge weights add up to less than zero
```

A negative cycle that the source cannot reach does not matter: from the Summit, which has no outgoing trails, the same graph returns its distances.

Edges whose weight is `NULL` are left out. Floating-point weights must be finite: a weight that is `NaN`, `inf` or `-inf` is an error. With integer weights, a distance that does not fit in a `BIGINT` is an out-of-range error. A source key that matches no node is an error too (`bellman_ford: the source vertex does not exist`).

## Cheapest path between two nodes (A*)

The `astar` function finds the cheapest path from one source node to one target node. Where `dijkstra` computes the distance to every node, `astar` is for a single pair: it uses the coordinates of the nodes to search toward the target first, so it usually looks at far fewer nodes, for example on a road network.

```sql
SELECT *
FROM astar('<property graph>', '<vertex label>', '<edge label>', '<weight property>',
           '<x property>', '<y property>', <source key>, <target key>);
```

- `<weight property>`: the property of the edge table that holds the weight of an edge (e.g., `km`). It must be numeric.
- `<x property>`, `<y property>`: two numeric properties of the vertex table that give the position of a node in the plane. They are property names, so a property renamed in the graph definition (`PROPERTIES (lon AS px)`) is passed by its new name.
- `<source key>`, `<target key>`: the values of the vertex table's key of the source and the target node, not their `rowid`s.

The query returns one row with two columns: **distance**, the cost of the cheapest path (a `BIGINT` for integer weights, a `DOUBLE` for floating-point and decimal weights), and **path**, the list of the keys of the nodes on that path, from the source to the target. Edges are followed in their direction. In a small town where the coordinates and the street lengths are both in kilometres:

```sql
CREATE TABLE Junction (id VARCHAR PRIMARY KEY, x DOUBLE, y DOUBLE);
CREATE TABLE Street (src VARCHAR, dst VARCHAR, km DOUBLE);
INSERT INTO Junction VALUES ('A', 0, 0), ('B', 4, 3), ('C', 8, 0), ('D', 4, -3), ('E', 12, 0);
INSERT INTO Street VALUES ('A', 'B', 5), ('B', 'C', 5.5), ('A', 'D', 5), ('D', 'C', 5), ('A', 'C', 12), ('C', 'E', 4);

CREATE PROPERTY GRAPH town
VERTEX TABLES (Junction)
EDGE TABLES (
  Street SOURCE KEY (src) REFERENCES Junction (id)
         DESTINATION KEY (dst) REFERENCES Junction (id)
);

SELECT distance, path
FROM astar('town', 'Junction', 'Street', 'km', 'x', 'y', 'A', 'E');
```

```sql { .yaml .no-copy }
┌──────────┬──────────────┐
│ distance │     path     │
│  double  │  varchar[]   │
├──────────┼──────────────┤
│     14.0 │ [A, D, C, E] │
└──────────┴──────────────┘
```

The direct street from `A` to `C` (12 km) and the route through `B` (10.5 km) are longer than the one through `D` (10 km). `unnest(path)` turns the path into one row per node. When the target cannot be reached, both columns are `NULL` (here from `E` back to `A`, since all streets are one-way); from a node to itself the distance is `0` and the path holds only that node.

The search is guided by the straight-line distance from each node to the target, computed from `<x property>` and `<y property>`. This finds the cheapest path only if no edge is shorter than the straight line between its two ends, so each weight must be at least the straight-line length of its edge, measured in the unit of the coordinates. `astar` checks every edge before it searches and raises an error instead of returning a path that might not be the cheapest. With the street from `C` to `E` set to 2 km, while `C` and `E` are 4 km apart:

```text
Invalid Input Error: astar: an edge of weight 2.0 brings a path 4.0 closer to the target in straight-line distance; every edge weight must be at least the straight-line distance between its endpoints
```

Edges whose weight is `NULL` are left out. A negative weight, a node with a `NULL` or infinite coordinate, and a source or target key that matches no node are errors too. The straight-line distance is the Euclidean distance in the plane; latitude and longitude are not treated as positions on a sphere. Each call searches for one pair; for several pairs, call `astar` once per pair.

## K-hop neighborhood

The `k_hop_neighborhood` function returns the ego network of one node: every node that the source reaches over at most `k` edges, the source included.

```sql
SELECT *
FROM k_hop_neighborhood('<property graph>', '<vertex label>', '<edge label>', <source key>, <k>);
```

- `<source key>`: the value of the vertex table's key of the source node (e.g., `2`), not its `rowid`.
- `<k>`: the largest number of edges a path may have; `0` returns only the source.

The query returns the **primary key** of the vertex table and **hops**, a `BIGINT`: the number of edges on a shortest path from the source. Nodes further away than `k` are not in the result. Edges are followed in their direction. The cities within two roads of Utrecht in the road graph above:

```sql
SELECT c.name, n.hops
FROM k_hop_neighborhood('roads', 'City', 'Road', 2, 2) n
JOIN City c ON c.id = n.id
ORDER BY n.hops, c.name;
```

```sql { .yaml .no-copy }
┌───────────┬───────┐
│   name    │ hops  │
│  varchar  │ int64 │
├───────────┼───────┤
│ Utrecht   │     0 │
│ Arnhem    │     1 │
│ Amsterdam │     2 │
└───────────┴───────┘
```

Zwolle and Groningen are also reachable from Utrecht, but only over three or more roads. A source key that matches no node is an error (`k_hop_neighborhood: the source vertex does not exist`), as are a `NULL` source and a `NULL` or negative `k`.

The function returns the nodes of the ego network, not its edges. To get the edges between them, join the edge table with the result on both its source and its destination key.

## Graph Coloring

The `graph_coloring` function gives every node a color such that no two nodes joined by an edge have the same color. This is useful for scheduling and partitioning: nodes of one color share no edge, so they can, for example, be processed at the same time without conflicts.

```sql
SELECT *
FROM graph_coloring('<property graph>', '<vertex label>', '<edge label>');
```

The query returns the **primary key** of the vertex table and a **color**, a `BIGINT` numbered from 0. The colors of the road graph above:

```sql
SELECT c.name, g.color
FROM graph_coloring('roads', 'City', 'Road') g
JOIN City c ON c.id = g.id
ORDER BY c.id;
```

```sql { .yaml .no-copy }
┌───────────┬───────┐
│   name    │ color │
│  varchar  │ int64 │
├───────────┼───────┤
│ Amsterdam │     0 │
│ Utrecht   │     2 │
│ Arnhem    │     1 │
│ Zwolle    │     2 │
│ Groningen │     0 │
└───────────┴───────┘
```

The colors are assigned greedily in largest-first (Welsh–Powell) order: nodes are visited by decreasing number of neighbors, and each gets the smallest color that none of its already colored neighbors has. A node with `d` neighbors therefore gets a color of at most `d`, and at most the maximum number of neighbors plus one colors are used. This is a heuristic: it is fast, but it does not always find the smallest possible number of colors. The result is the same on every run and for every thread count.

The graph is treated as undirected: the direction of an edge is ignored, an edge that occurs more than once counts once, and an edge from a node to itself is ignored. The edge table must connect the vertex table to itself.

## Label Propagation

The `label_propagation` function finds communities: groups of nodes that have many edges among themselves and few to the rest of the graph. Each node gets the number of its community.

```sql
SELECT *
FROM label_propagation('<property graph>', '<vertex label>', '<edge label>'
                       [, max_iterations := <n>] [, seed := <s>]);
```

- `max_iterations`: the largest number of passes over the nodes, a positive integer (default `10`).
- `seed`: the seed of the random order in which the nodes are visited, a non-negative integer (default `0`).

The query returns the **primary key** of the vertex table and a **community**, a `BIGINT`. Communities are numbered 0, 1, ... in the order of the `rowid` of their first node. In a small club of two friend triangles that share one friendship, and a pair of friends apart from the rest:

```sql
CREATE TABLE Member (id INTEGER PRIMARY KEY, name VARCHAR);
INSERT INTO Member VALUES (1, 'Ann'), (2, 'Bob'), (3, 'Cy'), (4, 'Di'), (5, 'Ed'), (6, 'Flo'), (7, 'Gus'), (8, 'Hal');
CREATE TABLE Friend (src INTEGER, dst INTEGER);
INSERT INTO Friend VALUES (1, 2), (2, 3), (3, 1), (3, 4), (4, 5), (5, 6), (6, 4), (7, 8);

CREATE PROPERTY GRAPH club
  VERTEX TABLES (Member)
  EDGE TABLES (
    Friend SOURCE KEY (src) REFERENCES Member (id)
           DESTINATION KEY (dst) REFERENCES Member (id)
  );

SELECT m.name, l.community
FROM label_propagation('club', 'Member', 'Friend') l
JOIN Member m ON m.id = l.id
ORDER BY m.id;
```

```sql { .yaml .no-copy }
┌─────────┬───────────┐
│  name   │ community │
│ varchar │   int64   │
├─────────┼───────────┤
│ Ann     │         0 │
│ Bob     │         0 │
│ Cy      │         0 │
│ Di      │         1 │
│ Ed      │         1 │
│ Flo     │         1 │
│ Gus     │         2 │
│ Hal     │         2 │
└─────────┴───────────┘
```

Every node starts in a community of its own. In each pass the nodes are visited in a random order, and a node joins the community that most of its neighbors belong to; when several are equally frequent, it stays in its own if that is one of them and otherwise picks one of them at random. The passes stop when one of them changes nothing, or after `max_iterations` passes. The result does not say which of the two happened, so on a large graph a higher `max_iterations` can give a different answer. The update rule is that of `asyn_lpa_communities` in networkx.

The random order depends only on `seed`, so the same graph and seed always give the same communities, for every thread count. Another seed can give other communities, in particular where the graph has no clear groups: label propagation is a fast heuristic, and on such a graph it tends to return many small communities. Passing the arguments by name, for example `label_propagation('club', 'Member', 'Friend', max_iterations := 20, seed := 7)`, gives the same result here. A value out of range is an error that names the argument:

```text
Invalid Input Error: The seed of label_propagation must be a non-negative integer, got -1.
```

The graph is treated as undirected: the direction of an edge is ignored, an edge that occurs more than once counts once, and an edge from a node to itself is ignored. A node without edges forms a community of its own. Edges have no weights.

## K-core

The `k_core` function computes the core number of every node. The k-core of a graph is the largest group of nodes in which every node has at least `k` neighbors inside the group; the core number of a node is the largest `k` for which it belongs to the k-core. A high core number marks a node in a densely connected part of the graph, while nodes on the fringe, such as the end of a chain, get a low one.

```sql
SELECT *
FROM k_core('<property graph>', '<vertex label>', '<edge label>');
```

The query returns the **primary key** of the vertex table and **core_number**, a `BIGINT`. In a club where Ann, Bob, Cy and Di are all friends with each other, Di is also in a triangle with Ed and Flo, and Gus has no friends:

```sql
CREATE TABLE Member (id INTEGER PRIMARY KEY, name VARCHAR);
INSERT INTO Member VALUES (1, 'Ann'), (2, 'Bob'), (3, 'Cy'), (4, 'Di'), (5, 'Ed'), (6, 'Flo'), (7, 'Gus');
CREATE TABLE Friend (src INTEGER, dst INTEGER);
INSERT INTO Friend VALUES (1, 2), (1, 3), (1, 4), (2, 3), (2, 4), (3, 4), (4, 5), (5, 6), (6, 4);

CREATE PROPERTY GRAPH club
  VERTEX TABLES (Member)
  EDGE TABLES (
    Friend SOURCE KEY (src) REFERENCES Member (id)
           DESTINATION KEY (dst) REFERENCES Member (id)
  );

SELECT m.name, k.core_number
FROM k_core('club', 'Member', 'Friend') k
JOIN Member m ON m.id = k.id
ORDER BY m.id;
```

```sql { .yaml .no-copy }
┌─────────┬─────────────┐
│  name   │ core_number │
│ varchar │    int64    │
├─────────┼─────────────┤
│ Ann     │           3 │
│ Bob     │           3 │
│ Cy      │           3 │
│ Di      │           3 │
│ Ed      │           2 │
│ Flo     │           2 │
│ Gus     │           0 │
└─────────┴─────────────┘
```

The four friends form a 3-core: each has three friends among them. Ed and Flo each have two friends, so they are in the 2-core but not in the 3-core, and Gus, without edges, gets 0. To keep only the k-core itself, filter on the core number, for example `WHERE k.core_number >= 3`, which here returns Ann, Bob, Cy and Di.

The graph is treated as undirected: the direction of an edge is ignored, an edge that occurs more than once (also in the opposite direction) counts once, and an edge from a node to itself is ignored. The result is the same on every run and for every thread count.

## PageRank

The **PageRank** algorithm ranks nodes based on their importance in a directed graph, where a node's rank is determined by the ranks of the nodes linking to it. In this example, we calculate the PageRank for each person in the graph.

The query syntax for calculating PageRank is as follows:

```sql
SELECT *
FROM pagerank('<property graph>', '<vertex label>', '<edge label>'
              [, damping_factor := <d>] [, convergence_threshold := <t>]);
```

- `<property graph>`: The name of the property graph (e.g., `snb`).
- `<vertex label>`: The vertex label representing the nodes (e.g., `Person`).
- `<edge label>`: The edge label representing the relationships (e.g., `Knows`).
- `damping_factor` (optional, default `0.85`): the probability that a random walk over the graph follows an edge instead of restarting at a random node, at least 0 and less than 1. A lower value brings the scores closer together; with `0` all nodes have the same score.
- `convergence_threshold` (optional, default `1e-6`): a positive number. The ranks are recomputed until no single rank changes by this much or more, so a smaller threshold gives more precise scores and takes longer.

The query returns a result with two columns:

1. **primary key** of the vertex table (the `id` of the person in this schema)
2. **pagerank** for each node, representing its importance in the graph.

This calculation assumes a directed edge table.
The scores of all nodes sum to 1, and up to the precision set by `convergence_threshold` they agree with `networkx.pagerank`, where the damping factor is called `alpha`. A node without outgoing edges shares its rank evenly among all nodes. The ranks are computed once per query, so the scores are the same whatever the number of threads (`SET threads = ...`).

Example query:

```sql
SELECT *
FROM pagerank('snb', 'Person', 'Knows');
```

A complete example on four pages, where page 4 has no outgoing links:

```sql
CREATE TABLE Page (id INTEGER PRIMARY KEY);
INSERT INTO Page VALUES (1), (2), (3), (4);
CREATE TABLE Link (src INTEGER, dst INTEGER);
INSERT INTO Link VALUES (1, 2), (2, 3), (3, 1), (1, 4);

CREATE PROPERTY GRAPH web
  VERTEX TABLES (Page)
  EDGE TABLES (
    Link SOURCE KEY (src) REFERENCES Page (id)
         DESTINATION KEY (dst) REFERENCES Page (id)
  );

SELECT id, round(pagerank, 4) AS pagerank
FROM pagerank('web', 'Page', 'Link')
ORDER BY id;
```

```text
┌───────┬──────────┐
│  id   │ pagerank │
│ int32 │  double  │
├───────┼──────────┤
│     1 │   0.3079 │
│     2 │   0.2138 │
│     3 │   0.2646 │
│     4 │   0.2138 │
└───────┴──────────┘
```

With a lower damping factor and a stricter threshold on the same graph:

```sql
SELECT id, round(pagerank, 4) AS pagerank
FROM pagerank('web', 'Page', 'Link', damping_factor := 0.5, convergence_threshold := 1e-9)
ORDER BY id;
```

```text
┌───────┬──────────┐
│  id   │ pagerank │
│ int32 │  double  │
├───────┼──────────┤
│     1 │   0.2857 │
│     2 │   0.2245 │
│     3 │   0.2653 │
│     4 │   0.2245 │
└───────┴──────────┘
```

A value out of range, `NULL` included, is an error that names the parameter. A damping factor of 1 is refused because the ranks need not converge without restarts:

```text
Invalid Input Error: The damping_factor of pagerank must be at least 0 and less than 1, got 1.0.
```

### Personalized PageRank

The `personalized_pagerank` function ranks the nodes by their importance as seen from one source node. Where `pagerank` measures importance in the whole graph, this answers which nodes matter most to a given node, for example to recommend pages or people close to it.

```sql
SELECT *
FROM personalized_pagerank('<property graph>', '<vertex label>', '<edge label>', <source key>);
```

- `<source key>`: the value of the vertex table's key of the source node (e.g., `2`), not its `rowid`.

The query returns the same two columns as `pagerank`: the **primary key** of the vertex table and **pagerank**. The rank is that of a random walk that follows the edges in their direction and, with probability 0.15 at each step, jumps back to the source instead of following an edge. A node without outgoing edges also sends its rank back to the source. The damping factor and the convergence threshold are fixed at the defaults of `pagerank` (0.85 and 1e-6), the ranks sum to 1, and up to the precision set by that threshold they agree with `networkx.pagerank` with the source as its `personalization`. A node that the source cannot reach has rank 0.

With the source page 2 in a graph of five pages, where page 4 has no outgoing links and no page links to page 5:

```sql
CREATE TABLE Page (id INTEGER PRIMARY KEY);
INSERT INTO Page VALUES (1), (2), (3), (4), (5);
CREATE TABLE Link (src INTEGER, dst INTEGER);
INSERT INTO Link VALUES (1, 2), (2, 3), (3, 1), (1, 4), (5, 1);

CREATE PROPERTY GRAPH web
  VERTEX TABLES (Page)
  EDGE TABLES (
    Link SOURCE KEY (src) REFERENCES Page (id)
         DESTINATION KEY (dst) REFERENCES Page (id)
  );

SELECT id, round(pagerank, 4) AS pagerank
FROM personalized_pagerank('web', 'Page', 'Link', 2)
ORDER BY id;
```

```text
┌───────┬──────────┐
│  id   │ pagerank │
│ int32 │  double  │
├───────┼──────────┤
│     1 │   0.2509 │
│     2 │   0.3473 │
│     3 │   0.2952 │
│     4 │   0.1066 │
│     5 │      0.0 │
└───────┴──────────┘
```

Page 5 links into the graph, but page 2 cannot reach it, so its rank is 0. From page 4, which has no outgoing links, every walk returns to page 4 at once, so it gets rank 1 and all other pages 0.

A source key that matches no node is an error (`personalized_pagerank: the source vertex does not exist`), as is a `NULL` source (`personalized_pagerank: the source vertex must not be NULL`). The function takes one source node; a restart set of several nodes, edge weights and the named parameters of `pagerank` are not supported.

## Hubs and Authorities (HITS)

The `hits` function gives every node of a directed graph two scores. A node has a high **authority** score when good hubs link to it, and a high **hub** score when it links to good authorities. Where PageRank gives one measure of importance, HITS tells the nodes that are worth reading apart from the nodes that point to them, for example papers and the surveys that cite them.

```sql
SELECT *
FROM hits('<property graph>', '<vertex label>', '<edge label>'
          [, max_iterations := <n>] [, tolerance := <t>]);
```

- `<property graph>`, `<vertex label>`, `<edge label>`: as for the functions above.
- `max_iterations`: the largest number of iterations, a positive integer (default `100`).
- `tolerance`: the iterations stop when the hub scores of all nodes together change by less than this, a finite number of at least 0 (default `1e-8`). With `0`, all `max_iterations` iterations run.

The query returns the **primary key** of the vertex table, **hub** and **authority**, both a `DOUBLE`. In a small web of sites that link to each other:

```sql
CREATE TABLE Site (id INTEGER PRIMARY KEY, name VARCHAR);
INSERT INTO Site VALUES (1, 'Directory'), (2, 'Blog'), (3, 'Forum'), (4, 'DuckDB'), (5, 'Python'), (6, 'Wiki'), (7, 'Archive');
CREATE TABLE Link (src INTEGER, dst INTEGER);
INSERT INTO Link VALUES (1, 4), (1, 5), (1, 6), (2, 4), (2, 5), (3, 4), (6, 4);

CREATE PROPERTY GRAPH sites
  VERTEX TABLES (Site)
  EDGE TABLES (
    Link SOURCE KEY (src) REFERENCES Site (id)
         DESTINATION KEY (dst) REFERENCES Site (id)
  );

SELECT s.name, round(h.hub, 4) AS hub, round(h.authority, 4) AS authority
FROM hits('sites', 'Site', 'Link') h
JOIN Site s ON s.id = h.id
ORDER BY s.id;
```

```sql { .yaml .no-copy }
┌───────────┬────────┬───────────┐
│   name    │  hub   │ authority │
│  varchar  │ double │  double   │
├───────────┼────────┼───────────┤
│ Directory │ 0.3542 │       0.0 │
│ Blog      │ 0.2915 │       0.0 │
│ Forum     │ 0.1771 │       0.0 │
│ DuckDB    │    0.0 │       0.5 │
│ Python    │    0.0 │    0.3229 │
│ Wiki      │ 0.1771 │    0.1771 │
│ Archive   │    0.0 │       0.0 │
└───────────┴────────┴───────────┘
```

Directory links to all three authorities and is the best hub; DuckDB, which four sites link to, is the best authority. Wiki is a bit of both, and Archive, which has no links, scores 0 twice.

Each column is scaled to sum to 1, as in `networkx.hits`. Other systems, Neo4j Graph Data Science among them, scale the scores so that their squares sum to 1; the ranking is the same, the numbers are not. When the edge table is empty, all scores are 0.

An edge that occurs more than once counts once per row, and an edge from a node to itself counts too. Edge weights are not supported.

In some graphs, for example one of several separate parts that are equally strong, more than one set of scores satisfies the definition. `hits` always starts with equal hub scores for all nodes and returns the scores it reaches from there, so the result is the same on every run and for every number of threads, but another system can give a different answer for such a graph.

Reaching `max_iterations` before the scores settle is not an error: the scores are returned as they are at that point. A value out of range is an error that names the argument:

```text
Invalid Input Error: The max_iterations of hits must be a positive integer, got 0.
```

## Community Detection (Leiden)

The `leiden` function divides the nodes into **communities**: groups of nodes with many edges between them and few edges to the rest of the graph. It runs the Leiden algorithm, which maximises modularity and guarantees that each community is connected.

```sql
SELECT *
FROM leiden('<property graph>', '<vertex label>', '<edge label>' [, resolution := <number>]);
```

- `<property graph>`, `<vertex label>`, `<edge label>`: as for the functions above.
- `resolution` (optional, default `1.0`): a positive number. A higher resolution gives more and smaller communities, a lower one fewer and larger communities.

The query returns the **primary key** of the vertex table and a **community** number. Communities are numbered `0, 1, 2, …` in the order of their first node by `rowid`. A node without edges forms a community of its own. Edge direction is ignored, every edge counts once (duplicate edges and edges in both directions do not add weight), and edge weights are not supported. The edge table must connect the vertex table to itself. The result is the same on every run and for every number of threads.

The following example has two triangles joined by one edge, and one person without edges:

```sql
CREATE TABLE Person (id INTEGER PRIMARY KEY, name VARCHAR);
INSERT INTO Person VALUES (1, 'Ann'), (2, 'Bob'), (3, 'Cy'), (4, 'Di'), (5, 'Ed'), (6, 'Flo'), (7, 'Gus');
CREATE TABLE Knows (src INTEGER, dst INTEGER);
INSERT INTO Knows VALUES (1, 2), (2, 3), (3, 1), (3, 4), (4, 5), (5, 6), (6, 4);

CREATE PROPERTY GRAPH friends
  VERTEX TABLES (Person)
  EDGE TABLES (
    Knows SOURCE KEY (src) REFERENCES Person (id)
          DESTINATION KEY (dst) REFERENCES Person (id)
          LABEL Knows
  );

SELECT p.name, l.community
FROM leiden('friends', 'Person', 'Knows') l
JOIN Person p ON p.id = l.id
ORDER BY p.id;
```

```sql { .yaml .no-copy }
┌─────────┬───────────┐
│  name   │ community │
│ varchar │   int64   │
├─────────┼───────────┤
│ Ann     │         0 │
│ Bob     │         0 │
│ Cy      │         0 │
│ Di      │         1 │
│ Ed      │         1 │
│ Flo     │         1 │
│ Gus     │         2 │
└─────────┴───────────┘
```

Each triangle is a community, and Gus, who has no edges, is a community alone. With `resolution := 0.01` the two triangles merge into community `0`, and Gus gets community `1`. A resolution that is zero, negative, `NULL` or not finite is an error: `The resolution of leiden must be a positive number, got 0.0.`

## Combining Graph Functions

Each call of a graph function computes its result independently, so several calls can be used in one query: joined with each other, over the same or different edge tables, in a subquery, or next to a `GRAPH_TABLE` with a path search. This makes it possible to compare measures side by side.

The following example uses a small graph with two edge tables over the same persons, and puts the PageRank over each edge table next to the local clustering coefficient:

```sql
CREATE TABLE Person (id INTEGER PRIMARY KEY, name VARCHAR);
INSERT INTO Person VALUES (1, 'Ann'), (2, 'Bob'), (3, 'Cy'), (4, 'Di'), (5, 'Ed');
CREATE TABLE Knows (src INTEGER, dst INTEGER);
INSERT INTO Knows VALUES (1, 2), (1, 3), (2, 3), (2, 4), (3, 4), (4, 5), (5, 1);
CREATE TABLE Follows (src INTEGER, dst INTEGER);
INSERT INTO Follows VALUES (2, 3), (3, 5), (4, 1), (1, 4);

CREATE PROPERTY GRAPH social
  VERTEX TABLES (Person)
  EDGE TABLES (
    Knows SOURCE KEY (src) REFERENCES Person (id)
          DESTINATION KEY (dst) REFERENCES Person (id),
    Follows SOURCE KEY (src) REFERENCES Person (id)
            DESTINATION KEY (dst) REFERENCES Person (id)
  );

SELECT id,
       round(k.pagerank, 4) AS pagerank_knows,
       round(f.pagerank, 4) AS pagerank_follows,
       round(c.local_clustering_coefficient, 4) AS lcc_knows
FROM pagerank('social', 'Person', 'Knows') k
JOIN pagerank('social', 'Person', 'Follows') f USING (id)
JOIN local_clustering_coefficient('social', 'Person', 'Knows') c USING (id)
ORDER BY id;
```

```text
┌───────┬────────────────┬──────────────────┬───────────┐
│  id   │ pagerank_knows │ pagerank_follows │ lcc_knows │
│ int32 │     double     │      double      │   float   │
├───────┼────────────────┼──────────────────┼───────────┤
│     1 │         0.2264 │           0.3554 │    0.3333 │
│     2 │         0.1262 │           0.0533 │    0.6667 │
│     3 │         0.1799 │           0.0986 │    0.6667 │
│     4 │         0.2365 │           0.3554 │    0.3333 │
│     5 │          0.231 │           0.1372 │       0.0 │
└───────┴────────────────┴──────────────────┴───────────┘
```

Each column holds the same values as the function called on its own. Every call builds its own in-memory representation of the graph, also when two calls use the same edge table, so a query with several calls over a large graph needs memory for each of them.

## Naming the Graph

The first argument of every graph function is the name of the property graph, written as it would be in SQL. Case does not matter, and the name can be qualified with a schema or an attached database, as in [`GRAPH_TABLE`](property_graph.md#qualified-names). With the `social` graph from the previous section:

```sql
SELECT *
FROM weakly_connected_component('memory.main.Social', 'Person', 'Follows')
ORDER BY id;
```

```text
┌───────┬─────────────┐
│  id   │ componentId │
│ int32 │    int64    │
├───────┼─────────────┤
│     1 │           3 │
│     2 │           4 │
│     3 │           4 │
│     4 │           3 │
│     5 │           4 │
└───────┴─────────────┘
```

Because the name is read as SQL, a dot separates its parts. A graph whose name itself contains a dot, created as `CREATE PROPERTY GRAPH "my.graph" ...`, is passed with its double quotes: `pagerank('"my.graph"', ...)`.

A graph that does not exist, or does not exist in the schema that is named, is a binder error:

```text
Binder Error: Property graph social_graph does not exist
```

The vertex and edge labels are matched in any case. An unknown label, a vertex label where an edge label is expected (or the other way round), and an edge table whose source is not the given vertex table are binder errors too, for example `Binder Error: Label 'nope' not found. Did you mean the edge label 'knows'?`.

The graph name and the labels, and the weight property of `dijkstra` and `bellman_ford`, must not be `NULL`. A `NULL` in any of them is an invalid-input error that names the function and the argument; a `NULL` graph name or label is reported before the graph is looked up, so also when the graph does not exist:

```text
Invalid Input Error: pagerank: the property graph name must not be NULL
```

!!! note "Arguments as string literals"
    Earlier versions of these docs passed the arguments as bare identifiers, for example `pagerank(snb, Person, Knows)`.
    DuckDB v2.0 deprecates this and prints a warning, so pass the names as string literals instead.
