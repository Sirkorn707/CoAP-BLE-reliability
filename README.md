# CoAP reliability for low-power BLE sensor nodes

How much does reliable delivery cost a battery-powered sensor? This project compares CoAP **Confirmable (CON)** and **Non-confirmable (NON)** messages (RFC 7252) for sensor nodes that report to a gateway. It uses a Monte Carlo model and checks the model against a real CoAP implementation (aiocoap) running over an emulated lossy link.

**Key result:** at 4% frame loss, CON delivers practically every reading for about 8% more transmissions plus one received ACK, while NON loses about 350 readings per node per year.

Course project for *Signalling and Management Systems*. The use case is a Raspberry Pi Zero 2 W data concentrator for an apiary, built in my engineering thesis, which will collect hourly readings from wireless beehive scales over Bluetooth LE.

![CON vs NON message exchange](figures/fig_con_non.png)

## Standards covered

| Standard | Role in the project |
| --- | --- |
| [RFC 7252](https://www.rfc-editor.org/rfc/rfc7252) – CoAP | message model, CON/NON, retransmission parameters |
| [RFC 7668](https://www.rfc-editor.org/rfc/rfc7668) / [RFC 9159](https://www.rfc-editor.org/rfc/rfc9159) | IPv6 over Bluetooth LE (star / mesh) |
| [draft-ietf-iotops-7228bis](https://datatracker.ietf.org/doc/draft-ietf-iotops-7228bis/) | classes of constrained devices (scale: C2–C3, gateway: C15) |
| [RFC 7967](https://www.rfc-editor.org/rfc/rfc7967) – No-Response option | fire-and-forget NON requests in the experiment |

## Method

**1. Model (`coap_sim.py`).** 10 nodes send one reading per hour for a year (87,600 readings per point). Every frame, request or ACK, is lost independently with probability *p* from 0 to 30%. CON uses the RFC 7252 defaults: ACK_TIMEOUT 2 s, ACK_RANDOM_FACTOR 1.5, MAX_RETRANSMIT 4. The results agree with the closed-form solution:

- P(NON delivered) = 1 − p
- P(CON delivered) = 1 − p⁵
- E[CON sends] = Σ_{k=0..4} (1 − (1 − p)²)^k

**2. Experiment (`coap_experiment.py`).** The same scenario runs on real CoAP code. 10 aiocoap clients send 50 readings each to an aiocoap server through a UDP proxy that drops every datagram with probability *p*. The server counts unique readings and the proxy counts frames in both directions. Everything runs on one machine over localhost.

## Results

![Delivered readings](figures/fig_delivery.png)
![Radio frames per reading](figures/fig_cost.png)

Model vs. real CoAP stack (500 readings per emulated point):

| p | CON sends/reading: model | CON sends/reading: aiocoap | CON delivered: model | CON delivered: aiocoap | NON delivered: model | NON delivered: aiocoap |
| --- | --- | --- | --- | --- | --- | --- |
| 4% | 1.084 | 1.094 | 100.0% | 100.0% | 96.0% | 95.4% |
| 10% | 1.232 | 1.254 | 100.0% | 100.0% | 90.1% | 88.8% |
| 20% | 1.557 | 1.572 | 99.97% | 99.8% | 80.0% | 78.6% |

The real stack needed within 2% of the sends the model predicts. It lost 1 CON reading out of 1,500, which is a plausible chance outcome at p = 20% for a sample this size. Raw data: [`results/`](results/). Full write-up: [`docs/Report_CoAP_over_BLE.pdf`](docs/Report_CoAP_over_BLE.pdf).

## How to run

Python 3.10+ on Linux, WSL, macOS or Windows.

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python coap_sim.py                 # seconds  -> results/simulation_results.csv
python plots.py                    # figures/fig_delivery.png, figures/fig_cost.png
python coap_experiment.py          # ~6 min   -> results/experiment_results.csv
python coap_experiment.py --loss 0.1 --readings 10   # quick demo, ~30 s
```

## Limitations

- *p* is the loss that CoAP sees after the BLE link layer's own retransmissions. It was not measured on a radio; it is swept as a sensitivity parameter. The experiment emulates loss on UDP, not on BLE.
- Losses are independent. Real links lose frames in bursts; a Gilbert–Elliott channel would be the next step.
- Cost is counted in frames, not joules. BLE connection setup and connection events are not modelled.

## Repository layout

```
coap_sim.py           Monte Carlo model
plots.py              figures from the model results
coap_experiment.py    aiocoap server + clients + lossy UDP proxy
results/              CSV results of the model and the experiment
figures/              charts and the CON/NON sequence diagram
docs/                 project report (PDF)
```

## License

MIT, see [LICENSE](LICENSE).
