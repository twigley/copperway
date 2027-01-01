"""Run with KiCad's own Python. prep IN OUT DSN: take the unlocked tracks and vias out, export. read UNROUTED SES OUT: import the session."""
import sys, pcbnew
m, a, b, c = sys.argv[1:5]
B = pcbnew.LoadBoard(a)
if m == "prep":
    T = list(B.GetTracks()); drop = [t for t in T if not t.IsLocked()]
    for t in drop: B.Delete(t)
    td = [z for z in B.Zones() if z.IsTeardropArea()]
    for z in td: B.Delete(z)
    pcbnew.SaveBoard(b, B, True)
    print("removed", len(drop), "kept", len(T) - len(drop), "teardrops", len(td), "dsn", pcbnew.ExportSpecctraDSN(B, c))
else:
    ok = pcbnew.ImportSpecctraSES(B, b); pcbnew.SaveBoard(c, B, True); print("import", ok, "tracks", len(B.GetTracks()))
