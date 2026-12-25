def compact_trace(trace: list[str], edge: int = 100) -> list[str]:
    if len(trace) <= 2 * edge:
        return trace[:]
    keep = set(range(edge)) | set(range(len(trace) - edge, len(trace)))
    seen: set[tuple[str, ...]] = set()
    starts = [
        i
        for i, line in enumerate(trace)
        if len(line.split()) >= 9 and line.split()[3] == "FETCH"
    ]
    for start, end in zip(starts, starts[1:] + [len(trace)]):
        keys: set[tuple[str, ...]] = set()
        for line in trace[start:end]:
            parts = line.split()
            signal, arg, successor, pc, opcode = (
                parts[3],
                parts[4],
                parts[5],
                parts[6],
                parts[8],
            )
            bus = line.split(" bus=")[-1].split("[")[0].split(":")[0]
            old_pc, new_pc = pc.removeprefix("PC=").split("->")
            taken = str(old_pc != new_pc) if signal == "BRANCH" else ""
            keys.add((opcode, signal, arg, successor, bus, taken))
        if keys - seen:
            keep.update(range(start, end))
            seen.update(keys)
    result = []
    previous = -1
    for i in sorted(keep):
        if i > previous + 1:
            result.append(f"... {i - previous - 1} microticks omitted ...")
        result.append(trace[i])
        previous = i
    return result


def memory_changes(initial: bytes, final: bytearray) -> list[dict[str, int | str]]:
    before = initial.ljust(len(final), b"\0")
    result: list[dict[str, int | str]] = []
    start: int | None = None
    for address in range(len(final) + 1):
        changed = address < len(final) and final[address] != before[address]
        if changed and start is None:
            start = address
        elif not changed and start is not None:
            result.append({"address": start, "bytes": final[start:address].hex()})
            start = None
    return result
