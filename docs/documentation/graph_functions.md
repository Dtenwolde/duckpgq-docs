# Graph Functions

DuckPGQ provides a range of graph algorithms that allow you to conveniently analyze your data directly within DuckDB.

**Supported algorithms:**

- Local Clustering Coefficient
- Weakly Connected Component
- Strongly Connected Component
- PageRank
- Community detection (Leiden)
- Weighted shortest paths from one source (Dijkstra)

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

The underlying graph is treated as undirected for the purposes of this calculation.

Example query:

```sql
SELECT *
FROM local_clustering_coefficient('snb', 'Person', 'Knows');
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

## Strongly Connected Component

A **Strongly Connected Component (SCC)** is a group of nodes in which every node can reach every other node by following the edges in their direction. The syntax and the result are those of the weakly connected component:

```sql
SELECT *
FROM strongly_connected_component('<property graph>', '<vertex label>', '<edge label>');
```

The query returns the **primary key** of the vertex table and a **componentId**, the lowest `rowid` among the nodes of the component. The edge table must connect the vertex table to itself.

The examples of this section and the next use a small graph of roads between cities:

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

Edges whose weight is `NULL` are left out. A negative weight is an error (`dijkstra requires non-negative edge weights, ...`), as is a source key that matches no node. The edge table must connect the vertex table to itself.

## PageRank

The **PageRank** algorithm ranks nodes based on their importance in a directed graph, where a node's rank is determined by the ranks of the nodes linking to it. In this example, we calculate the PageRank for each person in the graph.

The query syntax for calculating PageRank is as follows:

```sql
SELECT *
FROM pagerank('<property graph>', '<vertex label>', '<edge label>');
```

- `<property graph>`: The name of the property graph (e.g., `snb`).
- `<vertex label>`: The vertex label representing the nodes (e.g., `Person`).
- `<edge label>`: The edge label representing the relationships (e.g., `Knows`).

The query returns a result with two columns:

1. **primary key** of the vertex table (the `id` of the person in this schema)
2. **pagerank** for each node, representing its importance in the graph.

This calculation assumes a directed edge table.
The algorithm uses a damping factor of 0.85 and a tolerance of 1e-6.

Example query:

```sql
SELECT *
FROM pagerank('snb', 'Person', 'Knows');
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
│     1 │         0.2136 │           0.3212 │    0.3333 │
│     2 │         0.1191 │           0.0482 │    0.6667 │
│     3 │         0.1697 │           0.0891 │    0.6667 │
│     4 │         0.2231 │           0.3212 │    0.3333 │
│     5 │          0.218 │           0.1239 │       0.0 │
└───────┴────────────────┴──────────────────┴───────────┘
```

Each column holds the same values as the function called on its own. Every call builds its own in-memory representation of the graph, also when two calls use the same edge table, so a query with several calls over a large graph needs memory for each of them.

!!! note "Arguments as string literals"
    Earlier versions of these docs passed the arguments as bare identifiers, for example `pagerank(snb, Person, Knows)`.
    DuckDB v2.0 deprecates this and prints a warning, so pass the names as string literals instead.
