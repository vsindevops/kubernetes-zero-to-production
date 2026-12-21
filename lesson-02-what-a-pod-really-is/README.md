# Lesson 2: What a Pod really is

▶ **Video:** goes live on Saturday 16 January 2027 at 9 PM IST.

**Goal:** find out what a Pod really is by breaking one: two containers in one Pod can't listen on the same port.

[`start/`](start) is where [lesson 1](../lesson-01-why-kubernetes-exists) ended: the app as one Pod with three containers.

```bash
cd lesson-02-what-a-pod-really-is
kubectl apply -f start/
```

```text
pod/scoreboard unchanged
```

If you're joining here, create the cluster first ([setup](../setup)). `apply` then says `pod/scoreboard created`, and `kubectl wait --for=condition=Ready pod/scoreboard --timeout=300s` waits until the Pod is ready.

## 1. A one-line change (`broken/`)

Your team has a rule: every service listens on port 8080. Someone applies it to the API. [`broken/pod.yaml`](broken/pod.yaml) is `start/` plus one setting on the `api` container, `PORT: "8080"`.

```bash
kubectl apply -f broken/
```

```text
The Pod "scoreboard" is invalid: spec: Forbidden: pod updates may not change fields other than `spec.containers[*].image`,`spec.initContainers[*].image`,`spec.activeDeadlineSeconds`,`spec.tolerations` (only additions to existing tolerations),`spec.terminationGracePeriodSeconds` (allow it to be set to 1 if it was previously negative)
@@ -152,6 +152,11 @@
    "EnvFrom": null,
    "Env": [
     {
+     "Name": "PORT",
+     "Value": "8080",
+     "ValueFrom": null
+    },
+    {
      "Name": "DB_HOST",
      "Value": "localhost",
      "ValueFrom": null
```

Kubernetes refuses: once a Pod exists, you can change its container images and very little else. To change anything more, you delete the Pod and create it again.

Source: [Pods: Pod update and replacement](https://v1-37.docs.kubernetes.io/docs/concepts/workloads/pods/#pod-update-and-replacement)

```bash
kubectl delete pod scoreboard
kubectl apply -f broken/
kubectl get pods
```

```text
pod "scoreboard" deleted from default namespace
```

```text
pod/scoreboard created
```

```text
NAME         READY   STATUS              RESTARTS   AGE
scoreboard   0/3     ContainerCreating   0          1s
```

A few seconds later:

```bash
kubectl get pods
```

```text
NAME         READY   STATUS   RESTARTS     AGE
scoreboard   2/3     Error    1 (2s ago)   3s
```

And a minute and a half after that:

```text
NAME         READY   STATUS   RESTARTS      AGE
scoreboard   2/3     Error    3 (78s ago)   93s
```

`READY 2/3`: one of the three containers isn't running, and `RESTARTS` keeps climbing. `STATUS` says `Error` most of the time. Now and then it says `CrashLoopBackOff`, and for a second after each restart even `3/3 Running`. They all point at the same problem: a container keeps stopping, and Kubernetes keeps starting it again.

## 2. Find the cause

`kubectl describe` shows everything Kubernetes knows about the Pod. Here is the `api` container, and the events at the end:

```bash
kubectl describe pod scoreboard
```

```text
...
  api:
    Container ID:   containerd://a4e30ffae9c6eefc6dd3121ad4e2cf2be3e6f5e13d9f45d7540db19cc8f30b6f
    Image:          ghcr.io/vsindevops/scoreboard-api:1.0.0
    Image ID:       ghcr.io/vsindevops/scoreboard-api@sha256:97dd264e05dd4a6dfeb1de5fc92c09b0f0952dd4bee415f15e2ad0a0d7b85d89
    Port:           <none>
    Host Port:      <none>
    State:          Terminated
      Reason:       Error
      Exit Code:    1
      Started:      Mon, 21 Dec 2026 13:37:38 +0530
      Finished:     Mon, 21 Dec 2026 13:37:38 +0530
    Last State:     Terminated
      Reason:       Error
      Exit Code:    1
      Started:      Mon, 21 Dec 2026 13:37:10 +0530
      Finished:     Mon, 21 Dec 2026 13:37:10 +0530
    Ready:          False
    Restart Count:  3
...
Events:
  Type     Reason     Age                From               Message
  ----     ------     ----               ----               -------
  Normal   Scheduled  94s                default-scheduler  Successfully assigned default/scoreboard to zero2prod-worker
  Normal   Pulled     93s                kubelet            spec.containers{web}: Container image "ghcr.io/vsindevops/scoreboard-web:1.0.0" already present on machine and can be accessed by the pod
  Normal   Created    93s                kubelet            spec.containers{web}: Container created
  Normal   Started    93s                kubelet            spec.containers{web}: Container started
  Normal   Pulled     93s                kubelet            spec.containers{db}: Container image "postgres:18.7-alpine" already present on machine and can be accessed by the pod
  Normal   Created    93s                kubelet            spec.containers{db}: Container created
  Normal   Started    93s                kubelet            spec.containers{db}: Container started
  Normal   Pulled     51s (x4 over 93s)  kubelet            spec.containers{api}: Container image "ghcr.io/vsindevops/scoreboard-api:1.0.0" already present on machine and can be accessed by the pod
  Normal   Created    51s (x4 over 93s)  kubelet            spec.containers{api}: Container created
  Normal   Started    51s (x4 over 93s)  kubelet            spec.containers{api}: Container started
  Warning  BackOff    50s (x3 over 91s)  kubelet            spec.containers{api}: Back-off restarting failed container api in pod scoreboard_default(031c2808-78d1-4ff3-b407-82c35ac706e7)
```

`api` stopped with exit code 1, and Kubernetes keeps restarting it, with a back-off: a wait before each new try.

(`kubectl events --for pod/scoreboard` lists events too, but it matches by name. It mixes in the events of the Pod you deleted in step 1, which was also called `scoreboard`. `describe` shows only this Pod's.)

To see why it stops, read its logs. With three containers in the Pod, `kubectl logs` picks the first one, `web`, and says so on its first line:

```bash
kubectl logs scoreboard
```

```text
Defaulted container "web" out of: web, api, db
/docker-entrypoint.sh: /docker-entrypoint.d/ is not empty, will attempt to perform configuration
...
```

Name the container with `-c`:

```bash
kubectl logs scoreboard -c api
```

```text
2026-12-21T08:07:38Z INFO    scoreboard-api 1.0.0 starting (host scoreboard, port 8080)
2026-12-21T08:07:38Z ERROR   cannot listen on port 8080: [Errno 98] Address already in use
```

There it is: `api` wants port 8080, and something already has it.

What about `--previous`, the usual advice for a crashing container? It shows the run before the current one:

```bash
kubectl logs scoreboard -c api --previous
```

```text
unable to retrieve container logs for containerd://fc5c303317b8d0d4a9cfc718065f06b11702f4ae20b7a850a0e7b9e32a1e8ea0
```

Kubernetes keeps only the most recent stopped copy of each container. While `STATUS` says `Error`, that copy is the run `-c api` just showed you, so there is nothing older. Once `api` has restarted, `--previous` shows the crashed run.

Source: [kubelet reference: `--maximum-dead-containers-per-container`, default 1](https://v1-37.docs.kubernetes.io/docs/reference/command-line-tools-reference/kubelet/)

### Why

A Pod has one network, and every container in it shares that network's IP address and ports. That's why `web` could reach the API on `localhost` in lesson 1. It also means two containers in a Pod can't listen on the same port.

`web` (nginx) starts first and takes 8080. Now `api` wants 8080 too, so it can't listen, and it exits. Kubernetes restarts it, and it exits again. Each time, Kubernetes waits longer before the next try. The docs give the waits as 10 seconds, then 20, then 40, doubling up to 5 minutes. Measured on this lab: the first restart came after 1 second, then the waits were 13, 21, 60, 89 and 161 seconds.

Sources: [Pods: resource sharing and communication](https://v1-37.docs.kubernetes.io/docs/concepts/workloads/pods/#resource-sharing-and-communication), [Pod lifecycle: container restarts](https://v1-37.docs.kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#restart-policy)

## 3. The fix (`solution/`)

[`solution/pod.yaml`](solution/pod.yaml) gives `api` its own port again (8000), and lists the port each container listens on. Listing a port doesn't open or reserve it. It tells the next person which ports are taken, and `describe` shows it. It also earns you a warning: if two containers list the same port, `kubectl apply` says `Warning: spec.containers[1].ports[0]: duplicate port definition with spec.containers[0].ports[0]`. Only a warning, though: Kubernetes still accepts the Pod.

Source: [Pod API: `ports`](https://v1-37.docs.kubernetes.io/docs/reference/kubernetes-api/workload-resources/pod-v1/)

```bash
kubectl delete pod scoreboard
kubectl apply -f solution/
kubectl wait --for=condition=Ready pod/scoreboard --timeout=300s
kubectl get pod scoreboard -o wide
```

```text
pod "scoreboard" deleted from default namespace
```

```text
pod/scoreboard created
```

```text
pod/scoreboard condition met
```

```text
NAME         READY   STATUS    RESTARTS   AGE   IP           NODE               NOMINATED NODE   READINESS GATES
scoreboard   3/3     Running   0          1s    10.244.2.4   zero2prod-worker   <none>           <none>
```

```bash
kubectl describe pod scoreboard
```

```text
...
Containers:
  web:
    Container ID:   containerd://c892d66edc5f620cdbd243b5546ea3a44d145b9b9df03ee2ac75f8c5961af09b
    Image:          ghcr.io/vsindevops/scoreboard-web:1.0.0
    Image ID:       ghcr.io/vsindevops/scoreboard-web@sha256:9863c0064d9b04764d5908b16bbda3d2236cf4942a89ff84a0237d4179864d36
    Port:           8080/TCP
...
  api:
    Container ID:   containerd://54cabf265cd38c776b5cbddf06386be5ff129542a0673d1eb86c7094b91efa8f
    Image:          ghcr.io/vsindevops/scoreboard-api:1.0.0
    Image ID:       ghcr.io/vsindevops/scoreboard-api@sha256:97dd264e05dd4a6dfeb1de5fc92c09b0f0952dd4bee415f15e2ad0a0d7b85d89
    Port:           8000/TCP
...
  db:
    Container ID:   containerd://f948ca3da8e831c63b7d95e3baebe0fcf77d9eb9d1aba44a7269cba0f6dec88c
    Image:          postgres:18.7-alpine
    Image ID:       docker.io/library/postgres@sha256:8b91ad9fee480dd9c050dd82285299bd6922db2a7cf19afb00fdb936ec561ce5
    Port:           5432/TCP
...
```

One network, so `web` reaches the API on `localhost`. Ask it from inside the `web` container:

```bash
kubectl exec scoreboard -c web -- wget -qO- localhost:8000/api/version
```

```text
{"version":"1.0.0","pod":"scoreboard"}
```

## 4. What is actually running your containers

Each kind node is a Docker container, so `docker exec` runs a command on a node. Find the node that runs the Pod:

```bash
NODE=$(kubectl get pod scoreboard -o jsonpath='{.spec.nodeName}'); echo $NODE
```

```text
zero2prod-worker
```

On the node, the containers are run by containerd, a container runtime. `crictl` is a command-line tool for talking to runtimes like containerd. Each Pod gets a *sandbox* there:

```bash
docker exec $NODE crictl pods
```

```text
POD ID              CREATED              STATE               NAME                NAMESPACE           ATTEMPT             RUNTIME
500406d24c241       2 seconds ago        Ready               scoreboard          default             0                   (default)
0bc86a8db0abd       About a minute ago   NotReady            scoreboard          default             0                   (default)
bdc6d9dc7d90f       2 minutes ago        Ready               kube-proxy-pxrxc    kube-system         0                   (default)
d9e7b984d3f0e       2 minutes ago        Ready               kindnet-bcgqj       kube-system         0                   (default)
```

Two `scoreboard` sandboxes. The `Ready` one is your Pod. The `NotReady` one belonged to the broken Pod you deleted at the start of step 3: its containers are gone, and the node clears the sandbox away later. Now the containers:

```bash
docker exec $NODE crictl ps
```

```text
CONTAINER           IMAGE               CREATED             STATE               NAME                ATTEMPT             POD ID              POD                 NAMESPACE
f948ca3da8e83       cb8dc84633e5a       3 seconds ago       Running             db                  0                   500406d24c241       scoreboard          default
54cabf265cd38       9e564b1dc3647       3 seconds ago       Running             api                 0                   500406d24c241       scoreboard          default
c892d66edc5f6       07b026a23c4a1       3 seconds ago       Running             web                 0                   500406d24c241       scoreboard          default
93074c9f14021       8e13ccc0aaa68       2 minutes ago       Running             kindnet-cni         0                   d9e7b984d3f0e       kindnet-bcgqj       kube-system
a137ab972f818       550b682d81d41       2 minutes ago       Running             kube-proxy          0                   bdc6d9dc7d90f       kube-proxy-pxrxc    kube-system
```

`web`, `api` and `db` share one `POD ID`: they all live in the same sandbox. Each sandbox also runs one tiny process, `pause`:

```bash
docker exec $NODE pgrep -a pause
```

```text
353 /pause
359 /pause
1775 /pause
```

One `pause` for each `Ready` sandbox: yours, plus `kube-proxy` and `kindnet`, two Pods the cluster itself runs on every node. `pause` holds the Pod's network open, and the Pod's containers join it. That is what a Pod really is: a shared network, with containers inside. If a container crashes and restarts, as `api` did, the network stays.

Sources: [Windows containers in Kubernetes: pause container](https://v1-37.docs.kubernetes.io/docs/concepts/windows/intro/#pause-container) (it covers Linux too), [Debugging Kubernetes nodes with crictl](https://v1-37.docs.kubernetes.io/docs/tasks/debug/debug-cluster/crictl/)

## Next

[Lesson 3: Deployment](../lesson-03-deployment). Kubernetes restarted the crashing container on its own. Now delete the whole Pod: does anything bring it back?

## Tested with

| Tool | Version |
|---|---|
| Kubernetes | v1.37.0 |
| kubectl | v1.37.1 |
| kind | v0.33.0 |
| Docker Engine | 29.9.3 |
| Docker Compose | v5.7.1 |

Validated twice from a fresh cluster on 2026-12-21, on macOS (Apple silicon) with Docker Desktop. Names, IP addresses and times will differ on your machine.
