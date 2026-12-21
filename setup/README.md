# The lab cluster

Every lesson runs on one local Kubernetes cluster called `zero2prod`. [kind](https://kind.sigs.k8s.io/) builds it out of Docker containers: each Kubernetes machine (a *node*) is a container on your laptop.

| Node | Its job |
|---|---|
| `zero2prod-control-plane` | Runs Kubernetes itself: the API that `kubectl` talks to, and the parts that decide what runs where |
| `zero2prod-worker`, `zero2prod-worker2` | Run your app |

Kubernetes is v1.37.0. The node image is pinned by its digest in [`cluster.yaml`](cluster.yaml), so everyone gets the same cluster. It works on Intel/AMD and on Apple silicon or ARM.

## Create it

From the top folder of the repo:

```bash
kind create cluster --config setup/cluster.yaml
```

The first time, kind downloads the node image: about 390 MB on Intel/AMD, 355 MB on Apple silicon. After that it takes under a minute. kind also points `kubectl` at the new cluster (the context `kind-zero2prod`).

With the Scoreboard app running, the three nodes use about 1.5 GB of memory between them.

## Check it

```bash
kubectl get nodes
```

Right after creation the nodes can say `NotReady` for a few seconds. To wait until all three are `Ready`:

```bash
kubectl wait --for=condition=Ready nodes --all --timeout=180s
```

## Delete it

```bash
kind delete cluster --name zero2prod
```

This deletes only `zero2prod`. Any other kind cluster you have stays as it is.

## Two ports on your laptop

Later lessons reach the cluster through two ports on your laptop:

| On your laptop | Reaches, inside the cluster |
|---|---|
| `localhost:8080` | port 30080 on the nodes |
| `localhost:8443` | port 30443 on the nodes |

kind can only add these when it creates the cluster, so they are set up from day one. They listen on `127.0.0.1` only, so nobody else on your Wi-Fi can reach them.

If one of these ports is already taken, `kind create cluster` stops at `Preparing nodes` and removes the nodes it started. On Docker Desktop, the error ends with one of these lines:

- another program on your laptop has the port: `ports are not available: exposing port TCP 127.0.0.1:8080 -> 127.0.0.1:0: listen tcp4 127.0.0.1:8080: bind: address already in use`
- another container has it: `Bind for 127.0.0.1:8080 failed: port is already allocated`

On a Mac, `lsof -nP -iTCP:8080 -sTCP:LISTEN` shows which program has it. Stop that program, or change `hostPort` in `cluster.yaml`, and then use your port wherever a lesson says 8080 or 8443.

## Tested with

| Tool | Version |
|---|---|
| kind | v0.33.0 |
| kubectl | v1.37.1 |
| Kubernetes | v1.37.0 |
| Docker Engine | 29.9.3 (Docker Desktop 4.100.0 on macOS, Apple silicon) |

Tested on 17 December 2026.
