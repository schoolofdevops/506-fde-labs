-- One row per ticket first, then one row per category. Averages only: look at them, do not trust them yet.
WITH per_ticket AS (
  SELECT ticket_id,
         count(*) FILTER (WHERE kind = 'handoff') AS handoffs,
         count(*) FILTER (WHERE kind = 'reopen')  AS reopens
  FROM customer.ticket_events
  GROUP BY ticket_id
)
SELECT t.category,
       count(*)                                                        AS tickets,
       round(avg(s.queue_minutes), 1)                                  AS avg_queue_min,
       round(avg(s.evidence_minutes + s.reply_minutes), 1)             AS avg_active_min,
       round(100.0 * count(*) FILTER (WHERE p.reopens > 0) / count(*), 1) AS reopen_pct,
       round(coalesce(sum(p.handoffs), 0)::numeric / count(*), 2)      AS handoffs_per_ticket
FROM customer.tickets t
JOIN customer.time_spent s USING (ticket_id)
LEFT JOIN per_ticket p USING (ticket_id)
GROUP BY t.category
ORDER BY tickets DESC;
