# Deployment comparison

## Vendor-hosted
Application and model run at Quillstone, which holds the data. Corvane's network must allow traffic out to Quillstone. One risk: ticket text leaves Corvane's network, which the board has ruled out for now.

## Customer-cloud
Application and model run in Corvane's cloud account. Corvane operates and updates it. Data stays with Corvane. One risk: Corvane needs the people to run it and a way to get fixes from Quillstone without access.

## Restricted-network
The application runs inside Corvane's network with no outside route. The model is an endpoint inside the network, or there is none and the fixed workflow answers. Drafting is lost until a model is approved. One risk: updates and fixes arrive slowly because nothing can reach in.

## Best fit for this customer
restricted-network
