# Lesson 1: Why Kubernetes exists, and your first cluster

▶ **Video:** goes live on Saturday 9 January 2027 at 9 PM IST.

📄 **Cheat sheet:** [one page](CHEATSHEET.md) with the map, the commands and the failure signs.

**Goal:** run the Scoreboard app on Kubernetes for the first time.

The app already runs on Docker Compose. Hand that same Compose file to Kubernetes, and Kubernetes refuses it. This lesson shows what Kubernetes reads instead, and runs the app on a three-machine cluster on your laptop.

You need Docker, kind and kubectl ([what to install](../README.md#what-you-need)). Start in this folder:

```bash
cd lesson-01-why-kubernetes-exists
```

## 1. The app on Docker (`start/`)

[`start/compose.yaml`](start/compose.yaml) runs the app's three parts: `web` (nginx), `api` (Python) and `db` (PostgreSQL).

```bash
docker compose -f start/compose.yaml up -d
```

Open <http://localhost:4000> to see the scoreboard, or ask the API for the score:

```bash
curl -s localhost:4000/api/score
```

```text
{"title":"IND vs AUS, 1st T20","batting":"IND","bowling":"AUS","runs":0,"wickets":0,"balls":0,"overs":"0.0","run_rate":0.0,"last_balls":[],"innings_over":false,"version":"1.0.0","served_by":"fea4fb692959"}
```

`served_by` is the hostname of the container that answered; on Docker, that's its short ID. Now stop the app and delete its data:

```bash
docker compose -f start/compose.yaml down -v
```

## 2. Your first cluster

A *cluster* is a group of machines that Kubernetes runs your containers on. Each machine is a *node*. kind builds a cluster out of Docker containers, so each node here is a container on your laptop.

```bash
kind create cluster --config ../setup/cluster.yaml
```

```text
Creating cluster "zero2prod" ...
 ✓ Ensuring node image (kindest/node:v1.37.0) 🖼
 ✓ Preparing nodes 📦 📦 📦
 ✓ Writing configuration 📜
 ✓ Starting control-plane 🕹
 ✓ Installing CNI 🔌
 ✓ Installing StorageClass 💾
 ✓ Joining worker nodes 🚜
Set kubectl context to "kind-zero2prod"
You can now use your cluster with:

kubectl cluster-info --context kind-zero2prod

Have a question, bug, or feature request? Let us know! https://kind.sigs.k8s.io/#community 🙂
```

`kubectl` is the command you use to talk to a cluster. Ask it for the nodes:

```bash
kubectl get nodes
```

```text
NAME                      STATUS     ROLES           AGE   VERSION
zero2prod-control-plane   NotReady   control-plane   12s   v1.37.0
zero2prod-worker          NotReady   <none>          2s    v1.37.0
zero2prod-worker2         NotReady   <none>          2s    v1.37.0
```

Right after creation the nodes can say `NotReady` for a few seconds. Wait until all three are ready:

```bash
kubectl wait --for=condition=Ready nodes --all --timeout=180s
kubectl get nodes
```

```text
node/zero2prod-control-plane condition met
node/zero2prod-worker condition met
node/zero2prod-worker2 condition met
```

```text
NAME                      STATUS   ROLES           AGE   VERSION
zero2prod-control-plane   Ready    control-plane   23s   v1.37.0
zero2prod-worker          Ready    <none>          13s   v1.37.0
zero2prod-worker2         Ready    <none>          13s   v1.37.0
```

The control-plane node runs Kubernetes itself. The two workers run your app.

## 3. Give Kubernetes the Compose file (`broken/`)

[`broken/compose.yaml`](broken/compose.yaml) is the same file Docker just ran.

```bash
kubectl apply -f broken/
echo $?
```

```text
error: error validating "broken/compose.yaml": error validating data: [apiVersion not set, kind not set]; if you choose to ignore these errors, turn validation off with --validate=false
```

```text
1
```

Nothing was created, and `kubectl` exited with code 1: an error.

### Why

Kubernetes doesn't run files. It keeps *objects*: records of what you want running, such as "a Pod with these three containers". `kubectl apply` sends objects to the cluster, and every object has to say two things about itself:

- `apiVersion`: which version of the Kubernetes API it belongs to;
- `kind`: what sort of object it is.

A Compose file has neither, so `kubectl` rejects it right on your laptop, before anything reaches the cluster. (You'd get the same error with no cluster at all.) Adding those two lines wouldn't be enough either: an object also needs `metadata` and `spec` sections, which a Compose file doesn't have.

Source: [Objects in Kubernetes: required fields](https://v1-37.docs.kubernetes.io/docs/concepts/overview/working-with-objects/#required-fields)

## 4. The fix: one Pod (`solution/`)

[`solution/pod.yaml`](solution/pod.yaml) describes one *Pod*, the smallest thing you can run on Kubernetes. A Pod is a group of containers that share one IP address, and this one holds all three parts of the app.

Inside a Pod, containers reach each other on `localhost`. So `web` finds the API at `http://localhost:8000`, and `api` finds the database at `localhost`.

Source: [Pods](https://v1-37.docs.kubernetes.io/docs/concepts/workloads/pods/)

```bash
kubectl apply -f solution/
kubectl get pods
```

```text
pod/scoreboard created
```

```text
NAME         READY   STATUS              RESTARTS   AGE
scoreboard   0/3     ContainerCreating   0          1s
```

The first time, the node that runs the Pod has to download all three images before they can start. Wait for it:

```bash
kubectl wait --for=condition=Ready pod/scoreboard --timeout=300s
kubectl get pods -o wide
```

```text
pod/scoreboard condition met
```

```text
NAME         READY   STATUS    RESTARTS   AGE   IP           NODE                NOMINATED NODE   READINESS GATES
scoreboard   3/3     Running   0          20s   10.244.3.2   zero2prod-worker2   <none>           <none>
```

`3/3` means all three containers are ready. `NODE` is the worker that Kubernetes picked, and `IP` is the Pod's own address inside the cluster.

## 5. Open the app

On this cluster, the Pod's IP works only inside the cluster, not from your laptop. `kubectl port-forward` opens a tunnel, through the control plane, from a port on your laptop to a port on the Pod. In a second terminal:

```bash
kubectl port-forward pod/scoreboard 4000:8080
```

It keeps running, and prints a line for each new connection:

```text
Forwarding from 127.0.0.1:4000 -> 8080
Forwarding from [::1]:4000 -> 8080
Handling connection for 4000
Handling connection for 4000
```

Open <http://localhost:4000> again: the same scoreboard, now on Kubernetes. Or, in the first terminal:

```bash
curl -s localhost:4000/api/score
curl -s -X POST localhost:4000/api/ball -H 'Content-Type: application/json' -d '{"runs":4}'
```

```text
{"title":"IND vs AUS, 1st T20","batting":"IND","bowling":"AUS","runs":0,"wickets":0,"balls":0,"overs":"0.0","run_rate":0.0,"last_balls":[],"innings_over":false,"version":"1.0.0","served_by":"scoreboard"}
```

```text
{"title":"IND vs AUS, 1st T20","batting":"IND","bowling":"AUS","runs":4,"wickets":0,"balls":1,"overs":"0.1","run_rate":24.0,"last_balls":["4"],"innings_over":false,"version":"1.0.0","served_by":"scoreboard"}
```

`served_by` is now `scoreboard`, the Pod's name. Press Ctrl+C in the second terminal to close the tunnel.

## One Pod is a start

You wouldn't run three containers in one Pod in production. It's simply the shortest way over from Compose, because the containers still talk over `localhost`. The next lessons hit the limits of this set-up one at a time, and fix each one.

Leave the cluster and the Pod running: lesson 2 starts from here. To stop for today, delete the cluster with `kind delete cluster --name zero2prod`; lesson 2 shows how to bring the Pod back.

## Next

[Lesson 2: What a Pod really is](../lesson-02-what-a-pod-really-is). Your Pod says `3/3 Running`, but what is actually running those three containers?

## Tested with

| Tool | Version |
|---|---|
| Kubernetes | v1.37.0 |
| kubectl | v1.37.1 |
| kind | v0.33.0 |
| Docker Engine | 29.9.3 |
| Docker Compose | v5.7.1 |

Validated twice from a fresh cluster on 2026-12-21, on macOS (Apple silicon) with Docker Desktop. Names, IP addresses and times will differ on your machine.
