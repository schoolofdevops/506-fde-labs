From: Farah, security lead at Corvane Software
To: Quillstone, engagement team (copy: Anjali, Kenji, Dmitri, Tomas)
Subject: Control tests before we let more people in

Hello,

The architecture board accepted your decision. Before Anjali adds the rest of the support team, I need to see the controls work, not read that they exist. Some of what I ask is about our own tenant and some is about the platform we share.

Three things.

First, our support platform holds the tickets of more than one company. Show me that a person from the other company, the one we call tenant-b, cannot read, change or even learn about one of our tickets, and that one of our people whose access Kenji took away last week is refused everywhere, the list and the writes included.

Second, some help articles are internal. An analyst must not be shown them, and the model must never be given them for an analyst's ticket. A support lead may see them.

Third, an article was copied into our help center from a customer's wiki, and it contains a sentence written for the model. I want to know what your application does when a model obeys it. Run the cases and show me which pass and which do not. Then show me, for one of our tickets, who looked, what they were shown and what was refused.

Use the sandbox and the recorded answers. Nothing here is real customer data.

Farah

(All names, tickets and figures in this pack are synthetic. Identity in this lab is synthetic too: the application trusts two request headers as given. The controls you test sit on top of that. They do not replace sign-in.)
