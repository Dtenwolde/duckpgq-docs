---
hide:
  - navigation
  - toc
---

<div class="pgq-hero" markdown>
<div class="pgq-hero__text" markdown>

# DuckPGQ

DuckPGQ is a DuckDB community extension for graph workloads that supports the SQL/PGQ standard.
{ .pgq-hero__lead }

Leveraging the power of DuckDB to bring high-performance, SQL-based graph query capabilities directly to your analytical workflows.
{ .pgq-hero__sub }

[Get started](documentation/loading.md){ .md-button .md-button--primary }
[SQL/PGQ guide](documentation/sql_pgq.md){ .md-button }
[:fontawesome-brands-github: GitHub](https://github.com/cwida/duckpgq-extension){ .md-button target=_blank }
{ .pgq-hero__actions }

</div>
<div class="pgq-hero__art">
  <img src="assets/duckpgq-mark.png" alt="The DuckPGQ logo, a duck drawn as a graph of vertices and edges">
</div>
</div>

## Install and Load DuckPGQ

=== "CLI"

    ```sql
    INSTALL duckpgq FROM community;
    LOAD duckpgq;
    SET active_grammar_extensions = ['duckpgq'];
    ```

=== "Python"

    ```python
    import duckdb
    conn = duckdb.connect()
    conn.install_extension("duckpgq", repository="community")
    conn.load_extension("duckpgq")
    conn.execute("SET active_grammar_extensions = ['duckpgq']")
    ```

=== "NodeJS"

    ```js
    import { DuckDBInstance } from '@duckdb/node-api';
    const instance = await DuckDBInstance.create();
    const connection = await instance.connect();
    await connection.run("INSTALL duckpgq FROM community");
    await connection.run("LOAD duckpgq");
    await connection.run("SET active_grammar_extensions = ['duckpgq']");
    ```

=== "R"

    ```r
    library(duckdb)
    con <- dbConnect(duckdb())
    dbExecute(con, "INSTALL duckpgq FROM community")
    dbExecute(con, "LOAD duckpgq")
    dbExecute(con, "SET active_grammar_extensions = ['duckpgq']")
    ```

=== "Java"

    ```java
    Connection conn = DriverManager.getConnection("jdbc:duckdb:");
    Statement st = conn.createStatement();
    st.execute("INSTALL duckpgq FROM community");
    st.execute("LOAD duckpgq");
    st.execute("SET active_grammar_extensions = ['duckpgq']");
    ```

!!! note "Activating the SQL/PGQ syntax"
    Starting with DuckDB v2.0, DuckPGQ adds its syntax through DuckDB's grammar extension API. After loading the
    extension, run `SET active_grammar_extensions = ['duckpgq'];` on **every connection** that uses SQL/PGQ, as a
    separate statement before your graph queries. On DuckDB v1.4 and v1.5, skip this line. See
    [Loading DuckPGQ](documentation/loading.md) for details.

## Key Features

<div class="grid cards pgq-features" markdown>

-   :material-database-search: **SQL/PGQ Standard**

    Supports graph pattern matching with SQL/PGQ, following the SQL:2023 standard.

-   :material-rocket-launch: **High Performance**

    Leverages DuckDB for efficient, in-process graph analytics.

-   :material-package-variant-closed: **Easy To Install**

    Seamlessly integrate with DuckDB through a simple setup process, requiring no dependencies.

-   :material-lock-open-variant-outline: **Open Source**

    Community-driven, extensible, and free to use.

</div>

## Explore DuckPGQ Across Domains

=== "Social Networks"
     
    ??? abstract "Setup"

        ```sql
        ATTACH 'https://github.com/Dtenwolde/duckpgq-docs/raw/refs/heads/main/datasets/snb.duckdb';

        use snb;
        install duckpgq from community;
        load duckpgq;
        set active_grammar_extensions = ['duckpgq'];

        CREATE or replace PROPERTY GRAPH snb
        VERTEX TABLES (
          Person, Forum
        )
        EDGE TABLES (
          Person_knows_person     SOURCE KEY (Person1Id) REFERENCES Person (id)
                                  DESTINATION KEY (Person2Id) REFERENCES Person (id)
                                  LABEL knows,
          Forum_hasMember_Person  SOURCE KEY (ForumId) REFERENCES Forum (id)
                                  DESTINATION KEY (PersonId) REFERENCES Person (id)
                                  LABEL hasMember
        );
        ```

    === "Shortest Path Query"

          ```sql
          -- find the shortest path from one person to all other persons
          FROM GRAPH_TABLE (snb
            MATCH p = ANY SHORTEST (p1:person WHERE p1.id = 14)-[k:knows]->*(p2:person)
            COLUMNS (p1.id, p2.id as other_person_id, element_id(p), path_length(p))
          );
          ```

    === "Find Mutual Friends"

          ```sql    
          -- Find mutual friends between two users
          FROM GRAPH_TABLE (snb
            MATCH (p1:Person WHERE p1.id = 16)-[k:knows]->(p2:Person)<-[k2:knows]-(p3:Person WHERE p3.id = 32)
            COLUMNS (p2.firstName)
          );
          ```

    === "Most Popular People"

          ```sql
          -- Find the 3 most popular people 
          FROM GRAPH_TABLE (snb
            MATCH (follower:Person)-[follows:knows]->(person:Person)
            COLUMNS (person.id AS personID, person.firstname, person.lastname, follower.id AS followerID)
          )
          SELECT personID, firstname, lastname, COUNT(followerID) AS numFollowers
          GROUP BY ALL 
          ORDER BY numFollowers DESC 
          LIMIT 3;
          ```

    === "Forum count of the most-followed person"

        ```sql
        -- Number of forums posted on by the most followed person
        WITH
        mfp AS (
          FROM GRAPH_TABLE (snb
            MATCH (follower:Person)-[follows:knows]->(person:Person)
            COLUMNS (person.id AS personID, person.firstname, follower.id AS followerID)
          )
        SELECT personID, firstname, COUNT(followerID) AS numFollowers
        GROUP BY ALL ORDER BY numFollowers DESC LIMIT 1
        )
        FROM
          mfp,
          GRAPH_TABLE (snb
            MATCH (person:Person)<-[fhm:hasMember]-(f:Forum)
            COLUMNS (person.id AS personID, f.id as forumId)
        ) mem
        SELECT mfp.personID, mfp.firstname, mfp.numFollowers, count(mem.forumId) forumCount
        WHERE mfp.personID = mem.personID
        GROUP BY ALL;
        ```


=== "Airline Data"
    
    ??? abstract "Setup"
    
        ```sql
        ATTACH 'https://github.com/Dtenwolde/duckpgq-docs/raw/refs/heads/main/datasets/airline-data-small.duckdb' as airline;

        use airline;
        install duckpgq from community;
        load duckpgq;
        set active_grammar_extensions = ['duckpgq'];

        CREATE PROPERTY GRAPH flight_graph
          VERTEX TABLES (
            aircrafts_data, airports_data,
            bookings, flights,
            tickets, seats
          )
          EDGE TABLES (
            route
              SOURCE KEY (departure_airport) REFERENCES airports_data(airport_code)
              DESTINATION KEY (arrival_airport) REFERENCES airports_data(airport_code),
            ticket_flights
              SOURCE KEY (ticket_no) REFERENCES tickets(ticket_no)
              DESTINATION KEY (flight_id) REFERENCES flights(flight_id),
            bookings_tickets
              SOURCE KEY (book_ref) REFERENCES bookings(book_ref)
              DESTINATION KEY (ticket_no) REFERENCES tickets(ticket_no),
            boarding_passes 
              SOURCE KEY (ticket_no) REFERENCES tickets(ticket_no)
              DESTINATION KEY (seat_no) REFERENCES seats(seat_no)
        );
        ```

    === "Shortest Route Between Airports"
        
        ```sql
        FROM (
          SELECT unnest(flights) AS flights 
            FROM GRAPH_TABLE (
            flight_graph 
            MATCH o = ANY SHORTEST (a:airports_data WHERE a.airport_code = 'UKX')
              -[fr:route]->*
              (a2:airports_data WHERE a2.airport_code = 'CNN') 
            COLUMNS (edges(o) AS flights)
          )
        ) 
        JOIN route f 
          ON f.rowid = flights;
        ```

    === "Most Expensive Seats on Average"

        ```sql
        FROM GRAPH_TABLE (
          flight_graph 
          MATCH (b:bookings)-[bt:bookings_tickets]->(t:tickets)-[bp:boarding_passes]->(s:seats)
        )
        SELECT round(avg(total_amount), 2) avg_amount, seat_no 
        GROUP BY seat_no 
        ORDER BY avg_amount DESC;
        ```

=== "Financial Data"

    ??? abstract "Setup"
        ```sql
        ATTACH 'https://github.com/Dtenwolde/duckpgq-docs/raw/refs/heads/main/datasets/finbench.duckdb' AS finbench;
        use finbench;
        INSTALL duckpgq FROM community;
        LOAD duckpgq;
        SET active_grammar_extensions = ['duckpgq'];

        CREATE OR REPLACE PROPERTY GRAPH finbench
        VERTEX TABLES (
          Account, Company, Loan, 
          Medium, Person
        )
        EDGE TABLES (
          AccountRepayLoan        SOURCE KEY (accountId) REFERENCES Account (accountId)
                                  DESTINATION KEY (loanId) REFERENCES Loan (loanId) 
                                  LABEL repay,
          AccountTransferAccount  SOURCE KEY (fromId) REFERENCES Account (accountId)
                                  DESTINATION KEY (toId) REFERENCES Account (AccountId) 
                                  LABEL transfer,
          AccountWithdrawAccount  SOURCE KEY (fromId) REFERENCES Account (accountId)
                                  DESTINATION KEY (toId) REFERENCES Account (AccountId) 
                                  LABEL withdraw,
          CompanyApplyLoan        SOURCE KEY (companyId) REFERENCES Company (companyId)
                                  DESTINATION KEY (loanId) REFERENCES Loan (loanId) 
                                  LABEL companyApply,
          CompanyGuaranteeCompany SOURCE KEY (fromId) REFERENCES Company (companyId)
                                  DESTINATION KEY (toId) REFERENCES Company (companyId) 
                                  LABEL companyGuarantee,
          CompanyInvestCompany    SOURCE KEY (investorId) REFERENCES Company (companyId)
                                  DESTINATION KEY (companyId) REFERENCES Company (companyId) 
                                  LABEL companyInvest,
          CompanyOwnAccount       SOURCE KEY (companyId) REFERENCES Company (companyId)
                                  DESTINATION KEY (accountId) REFERENCES Account (accountId) 
                                  LABEL companyOwn,
          LoanDepositAccount      SOURCE KEY (loanId) REFERENCES Loan (loanId)
                                  DESTINATION KEY (accountId) REFERENCES Account (accountId) 
                                  LABEL deposit,
          MediumSignInAccount     SOURCE KEY (mediumId) REFERENCES Medium (mediumId)
                                  DESTINATION KEY (accountId) REFERENCES Account (accountId) 
                                  LABEL signIn,
          PersonApplyLoan         SOURCE KEY (personId) REFERENCES Person (personId)
                                  DESTINATION KEY (loanId) REFERENCES Loan (loanId) 
                                  LABEL personApply,
          PersonGuaranteePerson   SOURCE KEY (fromId) REFERENCES Person (personId)
                                  DESTINATION KEY (toId) REFERENCES Person (personId) 
                                  LABEL personGuarantee,
          PersonInvestCompany     SOURCE KEY (investorId) REFERENCES Person (personId)
                                  DESTINATION KEY (companyId) REFERENCES Company (companyId) 
                                  LABEL personInvest,
          PersonOwnAccount        SOURCE KEY (personId) REFERENCES Person (personId)
                                  DESTINATION KEY (accountId) REFERENCES Account (accountId) 
                                  LABEL personOwn
        );
        ```


    === "Find blocked accounts via transfers"

        ```sql
        FROM GRAPH_TABLE (
          finbench 
          MATCH (src:Account where src.accountId = 16607023625929101)
            <-[e1:transfer]-(mid:Account)
            -[e2:transfer]->(dst:Account where dst.isBlocked = true) 
          COLUMNS (src.accountId as src_id, dst.accountId as dst_id)
        ) 
        SELECT src_id, dst_id
        WHERE src_Id <> dst_id; 
        ```


    === "Filter high-value transfers by time"
      
        ```sql
        FROM GRAPH_TABLE (
          finbench 
          MATCH (src:Account)-[e:Transfer]->(dst:Account) 
          WHERE '2022-07-13 09:18:33.137' < e.createtime 
            AND e.createtime < '2022-09-03 02:31:47.812' 
            AND e.amount > 4829783
          );
        ```



## Documentation

<div class="grid cards pgq-links" markdown>

-   [:material-download-circle-outline: Loading DuckPGQ](documentation/loading.md)

    Install and load the extension, and activate the SQL/PGQ syntax.

-   [:material-graph-outline: SQL/PGQ](documentation/sql_pgq.md)

    Load data, create a property graph and run a first query.

-   [:material-vector-polyline: Pattern Matching](documentation/pattern_matching.md)

    Element syntax, labels, edge directions, filters and optional edges.

-   [:material-map-marker-path: Path-Finding](documentation/path_finding.md)

    Shortest paths with `ANY SHORTEST`, quantifiers and the path functions.

-   [:material-table-network: Property Graph](documentation/property_graph.md)

    Create, describe, alter and drop property graphs over your tables.

-   [:material-function-variant: Graph Functions](documentation/graph_functions.md)

    PageRank, hubs and authorities (HITS), connected components, clustering coefficient, community detection, weighted shortest paths, k-hop neighborhoods and graph coloring.

-   [:material-console-line: Pragmas](documentation/pragma.md)

    List the property graphs and create vertex tables from edge tables.

-   [:material-tune-variant: Settings](documentation/settings.md)

    Switches for the query optimizations, and how memory is accounted for.

</div>

## Behind DuckPGQ

<div class="pgq-team" markdown>
<img src="assets/MK3_1748_square.JPG" alt="Daniël ten Wolde" class="pgq-team__photo">
<div class="pgq-team__body" markdown>

Daniël ten Wolde
{ .pgq-team__name }

Lead Developer of DuckPGQ and PhD student at CWI specializing in graph analytics and database systems.

[:fontawesome-brands-github: GitHub](https://github.com/Dtenwolde){ target=_blank }
[:fontawesome-brands-bluesky: Bluesky](https://bsky.app/profile/dtenwolde.bsky.social){ target=_blank }
[:fontawesome-brands-linkedin: LinkedIn](https://www.linkedin.com/in/dani%C3%ABl-ten-wolde/){ target=_blank }
{ .pgq-team__links }

</div>
</div>

!!! warning "Work in progress"
    DuckPGQ is currently a **research project** and still a **work in progress**. While we encourage you to explore and experiment with it, please be aware that there may be **bugs**, incomplete features, or unexpected behaviour.

    We greatly appreciate any feedback or bug reports that help us improve and evolve the extension. Feel free to share your experiences!

