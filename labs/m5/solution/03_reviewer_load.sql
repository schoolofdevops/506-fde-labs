-- Which tickets would still need a person to look at them, even if a draft were ready?
WITH per_ticket AS (
  SELECT ticket_id,
         count(*) FILTER (WHERE kind = 'handoff') AS handoffs,
         count(*) FILTER (WHERE kind = 'reopen')  AS reopens
  FROM customer.ticket_events
  GROUP BY ticket_id
)
SELECT t.category,
       count(*) AS tickets,
       round(100.0 * count(*) FILTER (WHERE coalesce(p.handoffs, 0) = 0 AND coalesce(p.reopens, 0) = 0) / count(*), 1) AS plain_pct,
       round(100.0 * count(*) FILTER (WHERE coalesce(p.handoffs, 0) > 0 OR coalesce(p.reopens, 0) > 0) / count(*), 1) AS needs_a_person_pct
FROM customer.tickets t
LEFT JOIN per_ticket p USING (ticket_id)
GROUP BY t.category
ORDER BY needs_a_person_pct DESC;
