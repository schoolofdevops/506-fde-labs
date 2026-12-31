# Workflow analysis

All figures come from the synthetic October ticket history of Corvane Software.

## Current workflow

```mermaid
flowchart LR
  A["Ticket arrives"] --> B["Waits in the queue<br/>median 130 min"]
  B --> C["Analyst finds evidence in three systems<br/>median 18 min"]
  C --> D["Analyst writes the reply<br/>median 5 min"]
  D --> E{"Customer satisfied?"}
  E -->|"about 7 in 100 reopen"| B
  E -->|"yes"| F["Closed"]
```

## Proposed workflow

```mermaid
flowchart LR
  A["Ticket arrives"] --> B["Evidence panel is filled in at once<br/>plan, past tickets, runbook"]
  B --> C["Analyst takes the ticket<br/>queue target under 60 min"]
  C --> D["Analyst reads the evidence and writes the reply<br/>5 min plus a check"]
  D --> F["Closed"]
```

## Bottleneck

Waiting in the queue before anyone starts work. In data export, the largest category (1,508 tickets), the median ticket waits 130 minutes, then takes 18 minutes of evidence gathering and 5 minutes of writing. Waiting is about 85 percent of the time the ticket is worked on. The average wait looks like 252 minutes only because a few tickets waited for weeks, so I quote the median. Analysts spend most of their active time finding evidence, so the first change is to put the evidence in front of them. Whether that shortens the queue is a guess to test, not a result.
