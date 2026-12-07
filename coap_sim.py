"""
CoAP reliability simulation: Confirmable (CON) vs Non-confirmable (NON) messages
sent from battery-powered BLE sensor nodes (beehive scales) to a Raspberry Pi gateway.

Model (simple, Monte Carlo):
  * N_NODES scales, one reading per hour, one year of operation.
  * Every radio frame (request or ACK) is lost independently with probability p.
  * NON: the reading is sent once, no acknowledgement.
  * CON: RFC 7252, Section 4.2 / 4.8 default transmission parameters:
        ACK_TIMEOUT = 2 s, ACK_RANDOM_FACTOR = 1.5, MAX_RETRANSMIT = 4.
    Initial timeout is random in [2 s, 3 s] and doubles after each retransmission.
    The server sends an ACK for every copy it receives (duplicates are detected
    by Message ID and not stored twice).
  * A reading is "delivered" if at least one copy reaches the gateway.
  * Node radio cost = frames transmitted by the node + ACK frames it has to receive.
"""
import csv
import os
import random

ACK_TIMEOUT = 2.0
ACK_RANDOM_FACTOR = 1.5
MAX_RETRANSMIT = 4

N_NODES = 10
READINGS_PER_NODE = 24 * 365          # 1 reading per hour, 1 year
LOSS_RATES = [i / 100 for i in range(0, 31, 2)]
SEED = 7264


def send_non(p, rng):
    delivered = rng.random() >= p
    return delivered, 1, 0, 0.0          # delivered, tx frames, rx frames, latency


def send_con(p, rng):
    timeout = rng.uniform(ACK_TIMEOUT, ACK_TIMEOUT * ACK_RANDOM_FACTOR)
    delivered, tx, rx, elapsed = False, 0, 0, 0.0
    for attempt in range(MAX_RETRANSMIT + 1):
        tx += 1
        if rng.random() >= p:                # request reached the gateway
            delivered = True
            if rng.random() >= p:            # ACK reached the node -> done
                rx += 1
                return delivered, tx, rx, elapsed
        if attempt < MAX_RETRANSMIT:         # wait for timeout, then retransmit
            elapsed += timeout
            timeout *= 2
    return delivered, tx, rx, None           # gave up (no ACK received)


def simulate(p, sender, rng):
    n = N_NODES * READINGS_PER_NODE
    ok = tx = rx = 0
    latencies = []
    for _ in range(n):
        d, t, r, lat = sender(p, rng)
        ok += d
        tx += t
        rx += r
        if lat is not None:
            latencies.append(lat)
    return {
        "delivery": ok / n,
        "lost_per_node_year": (n - ok) / N_NODES,
        "tx_per_reading": tx / n,
        "frames_per_reading": (tx + rx) / n,
        "mean_latency_s": sum(latencies) / len(latencies) if latencies else 0.0,
    }


def analytic(p):
    q = (1 - p) ** 2                         # request AND ack succeed
    con_tx = sum((1 - q) ** k for k in range(MAX_RETRANSMIT + 1))
    return {"non_delivery": 1 - p, "con_delivery": 1 - p ** (MAX_RETRANSMIT + 1),
            "con_tx": con_tx}


def main():
    rng = random.Random(SEED)
    rows = []
    for p in LOSS_RATES:
        non = simulate(p, send_non, rng)
        con = simulate(p, send_con, rng)
        a = analytic(p)
        rows.append({
            "loss_p": p,
            "non_delivery": non["delivery"],
            "con_delivery": con["delivery"],
            "con_delivery_analytic": a["con_delivery"],
            "non_lost_per_node_year": non["lost_per_node_year"],
            "con_lost_per_node_year": con["lost_per_node_year"],
            "non_frames_per_reading": non["frames_per_reading"],
            "con_tx_per_reading": con["tx_per_reading"],
            "con_tx_analytic": a["con_tx"],
            "con_frames_per_reading": con["frames_per_reading"],
            "con_mean_latency_s": con["mean_latency_s"],
        })
    os.makedirs("results", exist_ok=True)
    with open("results/simulation_results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"p={r['loss_p']:.2f}  NON={r['non_delivery']*100:6.2f}%  "
              f"CON={r['con_delivery']*100:8.4f}% (analytic {r['con_delivery_analytic']*100:8.4f}%)  "
              f"lost/node/yr NON={r['non_lost_per_node_year']:6.0f} CON={r['con_lost_per_node_year']:5.1f}  "
              f"CON tx={r['con_tx_per_reading']:.3f} (analytic {r['con_tx_analytic']:.3f})  "
              f"frames={r['con_frames_per_reading']:.3f}  latency={r['con_mean_latency_s']:.2f}s")


if __name__ == "__main__":
    main()
