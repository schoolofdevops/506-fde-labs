From: Dmitri, product manager at Quillstone
To: Quillstone, engagement team
Subject: What in the Corvane connector is worth building once?

Hello,

The connector you built for Corvane works, and Anjali's team relies on it. I am now asked a different question by our product group: is any of it a product feature, or did we write a good one-off? I cannot answer that from the code, and I will not answer it from a feeling.

Rosa, the warehouse manager at Pellham Freight, reads her carrier's scan events through a feed of the same general kind: pages, a cursor, a status on every record, a rate limit. It is the only other source we have in the sandbox. I would like you to use it as a test.

Here is what I need.

First, a way to say what differs from one source to the next, as data and not as code. If the same connector code can read both sources from a small file for each, I want to see that run.

Second, one set of tests that both sources must pass. If it fails for the second source today, I want to see it fail, and see what the failure says. Then I want to see it pass.

Third, an honest sort of what you found: what is the same code for every source, what is the profile, and what could not be generalised, with the reason. Some things will stay Corvane's, and that is a good answer.

Fourth, counts. How often did each friction occur in what the application recorded, written as a count out of a total with the table it came from. If we only have one customer's data, write that down. A product proposal that says "customers want this" with one customer behind it will not survive the review.

If you have time after that, a one-page proposal to me: the problem with those counts, who else has it and how we know, the smallest change worth making, what stays customer-specific, the cost of not doing it, and one owner with a date.

Use the sandbox. Nothing here is real customer data, and every figure is made up.

Dmitri

(All names, tickets and figures in this pack are synthetic.)
