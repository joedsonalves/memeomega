---
tags: [trap]
---

# Two runners are not twice the collection

Starting the loop while another copy was already running produced a log so
interleaved that lines cut each other in half - and, far worse, the same work
done twice out of the same monthly allowance.

**Why it is easy to do:** the hunt is started from a `.bat`, from a terminal and
sometimes from a script, and none of those knew about the others. Nothing
crashes: both processes work perfectly, discover the same launches, measure them
twice and halve the month.

**The fix, already in the code:** the runner binds `127.0.0.1:8501` on start and
holds it for its lifetime. A second one cannot bind, says so, and steps aside.
A bound socket is a lock that cannot go stale, because it dies with the process
holding it - unlike a PID file, which survives a crash and then blocks the next
honest start.

**Related, and how this was found:** the dashboard was still serving code from
before a fix, so saving settings from that window re-applied an already-corrected
bug. Long-running helper processes keep the code they started with - restart
them after changing anything they import.
