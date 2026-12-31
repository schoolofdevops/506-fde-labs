# Three-minute demo

## The request
Marlow Pumps is a made-up pump maker. Its buyer asked for an agent that prevents stockouts, and I had twelve hours and no one to ask.

## The decision
I chose the weekly reorder, because that is where one missed part stops a line. The acceptance test names one measure, today's figure and how far it must fall.

## Run it
Now the proof. I clone the repository into an empty folder, with nothing from my working folder, and run python3 reproduce.py. It recounts the data and prints a PASS line.

## The outcome
The counted figure is seventeen stockout item-days. The after figure is simulated, from one assumption written in the repository. No agent ran at a customer.

## What next
With another week I would test the assumption against real orders, with the buyer watching.
