# Lesson 2 cheat sheet: what a Pod really is

Give the API one more setting, `PORT: "8080"`, and it crashes inside its Pod: `cannot listen on port 8080: [Errno 98] Address already in use`. The API is the only program in its container. But every container in a Pod shares one network: one IP address and one set of ports. nginx, in the `web` container, already listens on 8080.

## The map

```text
YOUR LAPTOP
│  kubectl ─────────────────────────────┐   talks to the control plane
│                                       │
└─ kind cluster "zero2prod"   (each node is a Docker container)
   ├─ zero2prod-control-plane  ◄────────┤   stores the Pod's record; the scheduler writes its node on it
   │                                    │
   ├─ zero2prod-worker                  │
   │    kubelet ────────────────────────┘   gets the Pods placed on this node from the control plane,
   │      │                                 starts their containers, and restarts them when they stop
   │      ▼
   │    containerd                          the container runtime: creates, starts and stops containers
   │      │
   │      ▼
   │    ┌─ sandbox = Pod "scoreboard"   10.244.1.2 ─────────────┐
   │    │  pause           starts first, and holds the network  │
   │    │  web :8080       api :8000       db :5432             │
   │    │  one IP, one set of ports: localhost between them     │
   │    └───────────────────────────────────────────────────────┘
   │    + two more sandboxes, each with its own pause: kube-proxy and kindnet
   │
   └─ zero2prod-worker2      its own kubelet, containerd, kube-proxy and kindnet
```

## The words

| Word | Meaning |
|---|---|
| Pod | the smallest thing you deploy in Kubernetes: one or more containers that always run together on one node. They share one network (one IP address, one set of ports, localhost between them) and one hostname, the Pod's name. They can share files too, through volumes. |
| kubelet | the program on every node that starts the containers of the Pods placed there, and restarts them when they stop |
| container runtime | the software that actually creates, starts and stops containers. kind's nodes use containerd. Docker Engine uses containerd too. |
| sandbox | the container runtime's word for a Pod: the space its containers share, with one network. `crictl pods` lists them. |
| `pause` | a tiny container that starts first in every sandbox and holds the Pod's network, so the other containers can crash and restart without losing it |
| `crictl` | a command-line tool for the container runtime on a node |
| restart policy | what happens when a container stops. A Pod's default is `Always`; Docker's default is `no`. Kubernetes makes a new container for each restart, in the same sandbox. Docker's restart policy starts the same container again. |
| back-off | the growing wait before each restart of a crashing container. The docs: the first restart comes at once, then 10 s, 20 s, 40 s, doubling, up to 5 minutes. Measured on this lab, the waits were never shorter than that, and sometimes longer. |
| `CrashLoopBackOff` | crash loop, plus back-off: a container keeps crashing, and the kubelet is waiting before its next try |
| `READY` | containers ready, out of the containers in the Pod. With no probes (lesson 10), ready means running. |
| `STATUS` | kubectl's one-word summary of the latest state Kubernetes recorded. During a crash loop it flips between `Error`, `CrashLoopBackOff` and, for about a second after each restart, `Running`. |
| phase | the Pod's own state: `Pending`, `Running`, `Succeeded`, `Failed` or `Unknown`. `kubectl describe` shows it as `Status:`. |
| `containerPort` | the port a container says it listens on, like `EXPOSE` in a Dockerfile. Listing a port doesn't open or reserve it. But if two containers list the same port, Kubernetes warns. |
| `--network container:<name>` | Docker's way to start a container inside another container's network. In a Pod, every container gets this, always. |
| sidecar | a helper container in the same Pod as the app, for things like logging, monitoring or security. It shares the Pod's ports. |

## The commands

```bash
kubectl get pods -o wide                       # READY, RESTARTS, the Pod's IP and NODE
kubectl describe pod scoreboard                # each container's State, Last State, Exit Code, Restart Count; Events
kubectl logs scoreboard -c api                 # one container's logs (without -c: the first container)
kubectl logs scoreboard -c api --previous      # the run before this one, if the node still has it
kubectl delete pod scoreboard                  # a Pod is mostly locked: to change more, delete it,
kubectl apply -f solution/                     # and create it again
kubectl wait --for=condition=Ready pod/scoreboard --timeout=300s
kubectl exec scoreboard -c web -- wget -qO- localhost:8000/api/version   # run a command in a container, like docker exec
NODE=$(kubectl get pod scoreboard -o jsonpath='{.spec.nodeName}'); echo $NODE   # the Pod's node
docker exec $NODE crictl pods                  # the sandboxes on that node (a kind node is a Docker container)
docker exec $NODE crictl ps                    # the containers, each with the POD ID of its sandbox
docker exec $NODE pgrep -a pause               # one pause process per running sandbox
```

## The failure signs

| You see | It means | Do this |
|---|---|---|
| `Forbidden: pod updates may not change fields other than` … | Once a Pod exists, you can change its images and very little else. | Delete the Pod and apply the file again. |
| `READY 2/3`, `RESTARTS` climbing | One container keeps crashing, and the kubelet keeps restarting it. | `kubectl describe pod` shows which one and its exit code. Then read its logs with `-c`. |
| `STATUS` flips between `Error`, `CrashLoopBackOff` and `Running` | It's one crash loop. `STATUS` is kubectl's summary of the latest recorded state, not the Pod's phase. | Watch `RESTARTS`. If it keeps climbing, it's a crash loop, whatever `STATUS` says. |
| `describe` says `Status: Running` while a container crash-loops | That's the Pod's phase: at least one of its containers is running or restarting. | Read each container's `State` and `Restart Count`. |
| `Defaulted container "web" out of: web, api, db` | Without `-c`, `kubectl logs` shows the first container in the file. | Add `-c <container>`. The annotation `kubectl.kubernetes.io/default-container: <name>` changes the default. |
| `Address already in use` in a Pod | Another container in the same Pod already listens on that port. | Give each container its own port, and list it under `ports:`. |
| `Warning: … duplicate port definition with …` | Two containers list the same `containerPort`. Kubernetes still creates the Pod. | Fix it: one of them won't be able to listen. |
| `--previous` says `unable to retrieve container logs for containerd://…` | The node keeps one stopped copy of each container. While `STATUS` says `Error`, that copy is the run you'd read without `--previous`. | Drop `--previous`. It works again once `STATUS` shows `CrashLoopBackOff` or `Running`. |
| The Pod's IP stays the same through restarts | The restarts happen inside the same sandbox, and `pause` holds the network. | Nothing to fix. |
| After delete and apply, the IP (and maybe the node) changed | It's a new Pod with the same name: a new sandbox, and its own IP, even on the same node. | Expected. Don't rely on a Pod's IP staying the same. |

## In production

- A Pod can carry sidecars that hold ports of their own. Istio, for example, is a service mesh: it handles the traffic between your services. In its sidecar mode it adds a proxy container to each Pod, and that proxy uses ports 15000, 15001, 15002, 15004, 15006, 15008, 15020, 15021, 15053 and 15090. Istio's docs say your app shouldn't use any of them.
- You'll rarely create Pods directly, as this lab does. The kubelet restarts containers, but nothing brings back a deleted Pod. Lesson 3 adds what does.

## The interview question

**"What is a Pod, and how is it different from a container?"**

A container runs one image. A Pod is the smallest thing you deploy in Kubernetes: one or more containers that always run together on one node. They share one network: one IP address, one set of ports, localhost between them. They can share storage too. The kubelet asks the runtime for a sandbox, held open by a tiny pause container. A crashed container restarts inside it, so the IP stays. A deleted Pod is gone; its replacement gets its own IP.

Tested with Kubernetes v1.37.0, kubectl v1.37.1 and kind v0.33.0. Sources: the Kubernetes v1.37 docs on [Pods](https://v1-37.docs.kubernetes.io/docs/concepts/workloads/pods/), [Pod lifecycle](https://v1-37.docs.kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/), [Components](https://v1-37.docs.kubernetes.io/docs/concepts/overview/components/), [the kubelet](https://v1-37.docs.kubernetes.io/docs/reference/command-line-tools-reference/kubelet/), [the CRI](https://v1-37.docs.kubernetes.io/docs/concepts/architecture/cri/), [the pause container](https://v1-37.docs.kubernetes.io/docs/concepts/windows/intro/#pause-container), [crictl](https://v1-37.docs.kubernetes.io/docs/tasks/debug/debug-cluster/crictl/), [Sidecar containers](https://v1-37.docs.kubernetes.io/docs/concepts/workloads/pods/sidecar-containers/), [kubectl logs](https://v1-37.docs.kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/) and [the Pod API's `ports`](https://v1-37.docs.kubernetes.io/docs/reference/kubernetes-api/workload-resources/pod-v1/); Docker's [networking](https://docs.docker.com/engine/network/), [containerd](https://docs.docker.com/engine/daemon/alternative-runtimes/), [restart policy](https://docs.docker.com/engine/containers/start-containers-automatically/) and [`EXPOSE`](https://docs.docker.com/reference/dockerfile/#expose) pages; and Istio's [What is Istio?](https://istio.io/latest/docs/overview/what-is-istio/) and [application requirements](https://istio.io/latest/docs/ops/deployment/application-requirements/).
