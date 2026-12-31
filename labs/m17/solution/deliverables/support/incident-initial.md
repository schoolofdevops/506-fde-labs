# Initial update

## Impact
Since the scheduled sync started failing, the saved copies of our tickets have not been refreshed. The ticket page kept offering drafts built from copies about three hours old. The page stayed up, and the health check said ok throughout.

## What is known
The ticketing system answers 429 to the list read our sync uses. The tickets shown a draft from an old copy are listed by the affected command from the trace file. We switched generation off, so the analysts work from the evidence panel and the ticketing system.

## What is not known
We do not yet know whether any analyst sent a reply based on one of those drafts. Please ask Tomas whether any reply went out since this morning.

## Next update time
In one hour, or sooner if the ticketing system stops answering 429 to the list read.
