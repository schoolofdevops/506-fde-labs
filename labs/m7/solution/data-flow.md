# Data flow

## Data flow diagram

```mermaid
flowchart LR
  subgraph caller_b["Caller (anyone who can reach port 8600)"]
    analyst["Analyst: browser or curl"]
  end
  subgraph host_b["Application host (the virtual machine Kenji owns)"]
    app["Inherited app, port 8600"]
    applog[("var/app.log")]
  end
  subgraph tix_b["Ticketing system (the customer's sandbox)"]
    tix["Ticketing API, port 8610"]
    tixlog[("var/ticketing.log")]
  end
  analyst -->|"GET /tickets/TKT-48213 with X-Lab-User, X-Lab-Tenant, X-Correlation-ID"| app
  app -->|"GET /tickets/TKT-48213 with Bearer token and X-Correlation-ID"| tix
  tix -->|"the ticket and its events as JSON"| app
  app -->|"the ticket page as HTML"| analyst
  app -.->|"one JSON line per event"| applog
  tix -.->|"one JSON line per request"| tixlog
```

## Trust boundaries

- Caller: whoever can reach port 8600. The app trusts the two lab headers as given, so the boundary is the network, not a sign-in.
- Application host: the virtual machine Kenji owns. The app, its settings file and its log live here.
- Ticketing system: the customer's own system. It decides who may read a ticket by the bearer token alone.

## What crosses each boundary

- Caller to Application host: a ticket id and two identity headers go in. A page with the ticket's subject, customer id and history comes out. Nothing proves who the caller is.
- Application host to Ticketing system: a ticket id, the bearer token and the correlation id go in. The ticket and its events come back as JSON. The token proves the app is allowed to read, not who asked.
- Both log files hold ticket ids and the user name. They hold no token.
