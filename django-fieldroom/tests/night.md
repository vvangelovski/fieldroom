# Three offline inspectors, phase 1

Base e0da0fa. These are explicit research tests. The older sync_lab suite records
a pre-incarnation server and is unsuitable as an oracle for this checkout.

## Predictions recorded before running

Use design §6 and ADRs 10–12. One job, three devices with independent queues
for one account, one alternate actor and a second workspace. Sequential SQLite
test requests with synthetic actors injected at authentication. No real network,
locking or browser. Bound schedules by all six permutations of three sends and
six orders of three snapshot replies. Simulate partitions by withholding messages,
clock offsets of ±365 days and an offline interval of 90 logical days.

1. With permanent receipts and unique commands, the first visible authorized edit
   wins. Completion hides the job. Duplicates and retries have one effect.
   After healing, complete serial snapshots and matching receipts should converge
   on visibility and the winner. Losers keep answers. A client using wall time
   or last arrival may resurrect a removed job. An unscoped client may consume
   a delayed receipt after switching account. Break each guard separately.
2. An authorized deletion followed by same-key, same-revision replacement must
   reject old writes and deletes but allow fresh intent. A late old deletion
   receipt must leave the new job intact. Denial must precede target comparison.
   Remove incarnation validation in the model as a negative control.
3. Reopen a tiny synthetic SQLite queue through one upgrade. Preserve exact bytes,
   quarantine unbound work, never attach today's identity. Deliberately rebind one
   legacy edit to demonstrate the consequence. Test the actual server response.
4. Stage one fixture PNG. A late upload after consumption should leave no second
   effect. Advance server time in data only and trigger cleanup with another tiny
   upload. The original command should need its file again. Compare keeping bytes
   with dropping them on staging as the browser source suggests.
5. Probe weak assumptions independently. Recycled numeric account keys may merge
   histories after account deletion. Compare a different account key and workspace.
   Deliberately duplicate a command UUID under two different intents. Expect POST
   rejection, but receipt lookup alone may not identify which edit won.

Minimize policy failures by trying subsequences in increasing length, at most
six events. For endpoint observations replay reduced scenarios from isolated test
fixtures. Distinguish application policies, documented preconditions and actual
server outcomes. No production changes.

## Reduction predictions

Initial combined account turnover observed both prior history and staged media.
Separate the two. A delete receipt, account replacement under the old numeric id
and a lookup should suffice. For media, start with no receipt, retain only the
upload and replace the old account after its job is removed. A new job should
need a fresh upload under a distinct key, but may consume the old upload under
a recycled key. Use separate transactions for controls. Also deliver an actual
delayed reply across an account switch and re-fetch under each actor.
