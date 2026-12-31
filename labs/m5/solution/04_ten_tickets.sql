-- Ten raw integrations tickets, with the teams each one was handed to.
SELECT t.ticket_id, t.subject,
       coalesce(string_agg(e.to_value, ' > ' ORDER BY e.ts) FILTER (WHERE e.kind = 'handoff'), 'no handoff') AS handed_to
FROM customer.tickets t
LEFT JOIN customer.ticket_events e USING (ticket_id)
WHERE t.category = 'integrations'
GROUP BY t.ticket_id, t.subject
ORDER BY t.ticket_id
LIMIT 10;
