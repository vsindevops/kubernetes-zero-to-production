# Lesson 1 cheat sheet: why Kubernetes exists

Docker runs a Compose file. Kubernetes refuses it: `apiVersion not set, kind not set`. `kubectl` rejects it right on your laptop, so nothing reaches the cluster. Kubernetes doesn't run files. It keeps **objects**: records of what you want running. Every object must say what it is (`kind`) and which version of the Kubernetes API it follows (`apiVersion`).

## The map

```text
YOUR LAPTOP
│  kubectl ────────────────────────┐   talks to the cluster's control plane
│  127.0.0.1:4000 ── port-forward ─┤   a tunnel, only while the command runs
│                                  │
└─ kind cluster "zero2prod"   (each node is a Docker container)
   ├─ zero2prod-control-plane  ◄───┘   stores your objects; the scheduler picks a node for each Pod
   │        │  the tunnel goes on to the Pod
   │        ▼
   ├─ zero2prod-worker      ┌─ Pod "scoreboard"   10.244.3.2 ────────┐
   │                        │  web :8080 → api :8000 → db :5432      │
   │                        │  one IP: they use localhost + a port   │
   │                        └────────────────────────────────────────┘
   └─ zero2prod-worker2
```

## The words

| Word | Meaning |
|---|---|
| cluster | a group of machines that Kubernetes runs your containers on |
| node | one machine in the cluster. With kind, each node is a Docker container. |
| control plane | the part of Kubernetes that stores what you ask for and decides where things run |
| worker | a node that runs your app |
| `kubectl` | the command you type to talk to Kubernetes, as you type `docker` to talk to Docker |
| Kubernetes API | the cluster's front door: `kubectl` sends everything there |
| object | a record of something you want in the cluster: the "desired state" |
| `kind` / `apiVersion` | what sort of object this is / which version of the Kubernetes API it follows |
| Pod | the smallest thing you can run: one or more containers that share one IP address and are always placed on the same node |
| scheduler | the part of the control plane that picks a node for each new Pod |
| port-forward | a tunnel from a port on your laptop, through the control plane, to a port on a Pod; open only while the command runs |

## The commands

```bash
kind create cluster --config ../setup/cluster.yaml             # the cluster: 1 control plane + 2 workers
kubectl get nodes                                              # NotReady for a few seconds, then Ready
kubectl wait --for=condition=Ready nodes --all --timeout=180s  # wait up to 3 minutes
kubectl apply -f solution/                                     # send the objects in solution/ to the cluster
kubectl get pods -o wide                                       # READY, STATUS, the Pod's IP and its NODE
kubectl wait --for=condition=Ready pod/scoreboard --timeout=300s
kubectl port-forward pod/scoreboard 4000:8080                  # laptop 4000 → Pod 8080 (Ctrl+C to stop)
kind delete cluster --name zero2prod                           # delete the whole cluster
```

## The failure signs

| You see | It means | Do this |
|---|---|---|
| `error validating data: [apiVersion not set, kind not set]` and exit code `1` | The file isn't a Kubernetes object (a Compose file, for example). `kubectl` rejects it on your laptop: nothing reaches the cluster, and nothing is created. | Write an object: `apiVersion`, `kind`, `metadata` (with a `name`), and `spec` (what you want). Adding the two lines to a Compose file isn't enough. Don't add `--validate=false`: it still fails. |
| `NotReady` right after `kind create cluster` | The nodes are still starting. | `kubectl wait --for=condition=Ready nodes --all --timeout=180s` |
| `0/3 ContainerCreating` | None of the Pod's three containers is ready yet. The Pod is on a node, and the node is still setting up its containers. The first time, that includes downloading the images. | Wait: `kubectl wait --for=condition=Ready pod/scoreboard --timeout=300s` |
| The Pod's IP doesn't answer from your laptop | On this cluster, Pod IPs work only inside the cluster, and your laptop isn't one of its nodes. | `kubectl port-forward pod/scoreboard 4000:8080` |
| `port-forward` never gives the prompt back | That's how it works: the tunnel lasts only while the command runs. | Use a second terminal. Ctrl+C closes the tunnel. |
| `served_by` is the Pod's name, not a container ID | Every container in a Pod sees the Pod's name as its hostname. | Nothing to fix: it tells you which Pod answered. |

## Not for production

All three containers share one Pod:
- They always land on one node, and they're deleted together.
- Copying the Pod copies the database, so two copies give two scores.
- Delete a lone Pod, and nothing brings it back.
- If its worker goes down, nothing replaces it: Kubernetes never moves a Pod to another node.

The next lessons fix these limits one at a time.

## The interview question

**"Why do we need Kubernetes if we have Docker?"**

Plain Docker runs containers on one machine. A restart policy brings a crashed container back, but only on that same machine. Kubernetes runs containers across a cluster of machines. It works from records: objects, each with an `apiVersion` and a `kind`, that say what you want running. It stores them in its control plane, picks a node for each Pod, and keeps working to make what's running match. So when a machine dies, and your records say "keep this running", Kubernetes starts a replacement on a healthy machine, without anyone typing a command.

Tested with Kubernetes v1.37.0, kubectl v1.37.1 and kind v0.33.0. Sources: the Kubernetes v1.37 docs on [Objects](https://v1-37.docs.kubernetes.io/docs/concepts/overview/working-with-objects/), [the Kubernetes API](https://v1-37.docs.kubernetes.io/docs/concepts/overview/kubernetes-api/), [Pods](https://v1-37.docs.kubernetes.io/docs/concepts/workloads/pods/), [Pod lifecycle](https://v1-37.docs.kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-fault-recovery), [Components](https://v1-37.docs.kubernetes.io/docs/concepts/overview/components/), [Port forwarding](https://v1-37.docs.kubernetes.io/docs/tasks/access-application-cluster/port-forward-access-application-cluster/) and [API server to kubelet](https://v1-37.docs.kubernetes.io/docs/concepts/architecture/control-plane-node-communication/#api-server-to-kubelet).
