# Lesson 3: Deployment

▶ **Video:** goes live on Saturday 23 January 2027 at 9 PM IST.

**Goal:** keep the app running when its Pod is deleted, with a Deployment.

[`start/`](start) is where [lesson 2](../lesson-02-what-a-pod-really-is) ended: one Pod, three containers, each on its own port.

```bash
cd lesson-03-deployment
kubectl apply -f start/
```

```text
pod/scoreboard unchanged
```

If you're joining here, create the cluster first ([setup](../setup)). `apply` then says `pod/scoreboard created`, and `kubectl wait --for=condition=Ready pod/scoreboard --timeout=300s` waits until the Pod is ready.

## 1. Make it restart itself? (`broken/`)

In lesson 2, Kubernetes restarted the crashing `api` container on its own. In Docker you'd ask for that with `restart: always`. [`broken/pod.yaml`](broken/pod.yaml) does the same for the Pod: `restartPolicy: Always`.

```bash
kubectl apply -f broken/
kubectl get pod scoreboard -o jsonpath='{.spec.restartPolicy}{"\n"}'
```

```text
pod/scoreboard configured
```

```text
Always
```

No error this time: `Always` is the default, so the Pod's settings didn't change. Your Pod had it all along. So delete the Pod, and see what happens:

```bash
kubectl delete pod scoreboard
kubectl get pods
```

```text
pod "scoreboard" deleted from default namespace
```

```text
No resources found in default namespace.
```

The app is gone, and nothing brings it back.

### Why

`restartPolicy` belongs to the Pod. It restarts the Pod's containers, inside that same Pod, on the same node. Once the Pod itself is deleted, there is nothing left to restart. Docker works the same way: `restart: always` restarts a container that exits, but not one you've removed.

Kubernetes treats Pods as disposable. Something else has to watch them and make new ones: a *controller*.

Sources: [Pod lifecycle: container restarts](https://v1-37.docs.kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#restart-policy), [Pods and fault recovery](https://v1-37.docs.kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-fault-recovery), [Pods: workload resources](https://v1-37.docs.kubernetes.io/docs/concepts/workloads/pods/#workload-resources-for-managing-pods)

## 2. The fix: a Deployment (`solution/`)

[`solution/deployment.yaml`](solution/deployment.yaml) is a *Deployment*, a controller for Pods. Its `template` is the same Pod as before, now with a *label*: a key-value tag, `app: scoreboard`. `replicas: 1` says how many copies to keep running, and `selector` says which Pods count as its own: the ones with that label. Lesson 4 covers labels properly.

```bash
kubectl apply -f solution/
kubectl rollout status deployment/scoreboard --timeout=300s
kubectl get deployment,replicaset,pods
```

```text
deployment.apps/scoreboard created
```

```text
Waiting for deployment "scoreboard" rollout to finish: 0 of 1 updated replicas are available...
deployment "scoreboard" successfully rolled out
```

```text
NAME                         READY   UP-TO-DATE   AVAILABLE   AGE
deployment.apps/scoreboard   1/1     1            1           1s

NAME                                   DESIRED   CURRENT   READY   AGE
replicaset.apps/scoreboard-77d45cd69   1         1         1       1s

NAME                             READY   STATUS    RESTARTS   AGE
pod/scoreboard-77d45cd69-9k8pr   3/3     Running   0          1s
```

The Deployment made a *ReplicaSet*, and the ReplicaSet made the Pod. The ReplicaSet's job is to keep the right number of Pods running. The Pod's name is the ReplicaSet's name plus a unique ending.

Sources: [Deployments](https://v1-37.docs.kubernetes.io/docs/concepts/workloads/controllers/deployment/), [ReplicaSet](https://v1-37.docs.kubernetes.io/docs/concepts/workloads/controllers/replicaset/)

Now delete the Pod again. `-l app=scoreboard` picks Pods by their label, so you don't need the name:

```bash
kubectl get pods -o name
kubectl delete pod -l app=scoreboard
kubectl get pods
```

```text
pod/scoreboard-77d45cd69-9k8pr
```

```text
pod "scoreboard-77d45cd69-9k8pr" deleted from default namespace
```

```text
NAME                         READY   STATUS              RESTARTS   AGE
scoreboard-77d45cd69-6xvvr   0/3     ContainerCreating   0          2s
```

A new Pod, with a new name. The ReplicaSet saw one Pod missing and made another.

## 3. Two copies, two scores

If one copy is good, are two better?

```bash
kubectl scale deployment scoreboard --replicas=2
kubectl rollout status deployment/scoreboard --timeout=300s
kubectl get pods -o wide
```

```text
deployment.apps/scoreboard scaled
```

```text
Waiting for deployment "scoreboard" rollout to finish: 0 of 2 updated replicas are available...
Waiting for deployment "scoreboard" rollout to finish: 1 of 2 updated replicas are available...
deployment "scoreboard" successfully rolled out
```

```text
NAME                         READY   STATUS    RESTARTS   AGE   IP           NODE                NOMINATED NODE   READINESS GATES
scoreboard-77d45cd69-6xvvr   3/3     Running   0          39s   10.244.1.2   zero2prod-worker2   <none>           <none>
scoreboard-77d45cd69-8gspj   3/3     Running   0          37s   10.244.3.6   zero2prod-worker    <none>           <none>
```

Open a tunnel to each copy. `&` runs each one in the background, and `>/dev/null 2>&1` hides its messages:

```bash
P1=$(kubectl get pods -l app=scoreboard -o name | sed -n 1p); P2=$(kubectl get pods -l app=scoreboard -o name | sed -n 2p); echo $P1 $P2
kubectl port-forward $P1 4000:8080 >/dev/null 2>&1 &
kubectl port-forward $P2 4001:8080 >/dev/null 2>&1 &
```

```text
pod/scoreboard-77d45cd69-6xvvr pod/scoreboard-77d45cd69-8gspj
```

Score a six on the first copy, then ask both for the score:

```bash
curl -s -X POST localhost:4000/api/ball -H 'Content-Type: application/json' -d '{"runs":6}'
curl -s localhost:4000/api/score
curl -s localhost:4001/api/score
```

```text
{"title":"IND vs AUS, 1st T20","batting":"IND","bowling":"AUS","runs":6,"wickets":0,"balls":1,"overs":"0.1","run_rate":36.0,"last_balls":["6"],"innings_over":false,"version":"1.0.0","served_by":"scoreboard-77d45cd69-6xvvr"}
```

```text
{"title":"IND vs AUS, 1st T20","batting":"IND","bowling":"AUS","runs":6,"wickets":0,"balls":1,"overs":"0.1","run_rate":36.0,"last_balls":["6"],"innings_over":false,"version":"1.0.0","served_by":"scoreboard-77d45cd69-6xvvr"}
```

```text
{"title":"IND vs AUS, 1st T20","batting":"IND","bowling":"AUS","runs":0,"wickets":0,"balls":0,"overs":"0.0","run_rate":0.0,"last_balls":[],"innings_over":false,"version":"1.0.0","served_by":"scoreboard-77d45cd69-8gspj"} 
```

Two copies, two different scores. Each Pod has its own `db` container, so each copy keeps its own database. Copying the whole Pod copied the database too.

Close the tunnels and go back to one copy:

```bash
kill %1 %2
kubectl scale deployment scoreboard --replicas=1
```

```text
deployment.apps/scoreboard scaled
```

## Next

Lesson 4: Labels, Selectors and Namespaces. It starts from this problem: two copies gave two scores, because the database was copied along with everything else.

## Tested with

| Tool | Version |
|---|---|
| Kubernetes | v1.37.0 |
| kubectl | v1.37.1 |
| kind | v0.33.0 |
| Docker Engine | 29.9.3 |
| Docker Compose | v5.7.1 |

Validated twice from a fresh cluster on 2026-12-17, on macOS (Apple silicon) with Docker Desktop. Names, IP addresses and times will differ on your machine.
