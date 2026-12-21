from collections import OrderedDict

import config


class VMState:
    def __init__(self):
        self.seen = OrderedDict()   # derniers msg_id
        self.pending = {}           # seq_no -> message en attente
        self.expected = None
        self.now = float("-inf")    # dernier emit_ts reçu


class Reorderer:
    def __init__(self):
        self.vms = {}

    def push(self, msg):
        """Renvoie (messages dans l'ordre, seq_no perdus, anomalie ou None)."""
        state = self.vms.setdefault(msg["vm_id"], VMState())
        if msg["msg_id"] in state.seen:
            return [], [], "DUPLICATE"
        state.seen[msg["msg_id"]] = None
        if len(state.seen) > 5000:
            state.seen.popitem(last=False)
        seq = msg["seq_no"]
        if state.expected is not None and seq < state.expected:
            return [], [], "TOO_LATE"
        state.pending[seq] = msg
        state.now = max(state.now, msg["_emit"])
        ready, lost = [], []
        self._release(state, ready, lost, state.now - config.MAX_LATENESS)
        return ready, lost, None

    def _release(self, state, ready, lost, limit):
        while state.pending:
            if state.expected in state.pending:
                ready.append(state.pending.pop(state.expected))
                state.expected += 1
                continue
            first = min(state.pending)
            if state.pending[first]["_ts"] > limit:
                return                      # le manquant peut encore arriver
            if state.expected is not None:  # il n'arrivera plus : trou de séquence
                vm = state.pending[first]["vm_id"]
                lost += [(vm, s) for s in range(state.expected, first)]
            state.expected = first

    def flush(self):
        ready, lost = [], []
        for state in self.vms.values():
            self._release(state, ready, lost, float("inf"))
        return ready, lost