# Data flow

## Data flow diagram
<!-- Draw one ticket's journey. Put each part inside a boundary with `subgraph`. Label every arrow with what travels. -->

```mermaid
flowchart LR
  analyst["Analyst: browser or curl"] --> app["Inherited app, port 8600"]
  app --> tix["Ticketing API, port 8610"]
```

## Trust boundaries
<!-- One bullet per boundary: its name, a colon, and who controls what is inside. Each name must also appear in the diagram. -->
- 

## What crosses each boundary
<!-- For each boundary: what goes in, what comes out, and what proves who is asking. -->
