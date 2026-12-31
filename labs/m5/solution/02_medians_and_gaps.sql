-- The median is the middle ticket, so a few extreme tickets cannot drag it.
-- The last column counts resolved tickets that have no first-response time.
SELECT t.category,
       round((percentile_cont(0.5) WITHIN GROUP (ORDER BY s.queue_minutes))::numeric, 1)                         AS median_queue_min,
       round((percentile_cont(0.5) WITHIN GROUP (ORDER BY s.evidence_minutes + s.reply_minutes))::numeric, 1)    AS median_active_min,
       count(*) FILTER (WHERE t.status IN ('resolved', 'closed') AND t.first_response_at IS NULL)               AS resolved_without_first_response
FROM customer.tickets t
JOIN customer.time_spent s USING (ticket_id)
GROUP BY t.category
ORDER BY count(*) DESC;
