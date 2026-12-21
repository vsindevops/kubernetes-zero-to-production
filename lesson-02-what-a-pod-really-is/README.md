# Lesson 2: What a Pod really is

▶ **Video:** goes live on Saturday 16 January 2027 at 9 PM IST.

📄 **Cheat sheet:** [one page](CHEATSHEET.md) with the map, the commands and the failure signs.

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
NAME         READY   STATUS    RESTARTS   AGE
scoreboard   3/3     Running   0          0s
```

Depending on the node, you'll see `3/3 Running` or `0/3 ContainerCreating` (that node is still downloading the images). Either way, a few seconds later, look again. Add `-o wide` this time, to see the Pod's IP address and node too:

```bash
kubectl get pods -o wide
```

```text
NAME         READY   STATUS   RESTARTS     AGE   IP           NODE                NOMINATED NODE   READINESS GATES
scoreboard   2/3     Error    1 (2s ago)   3s    10.244.3.3   zero2prod-worker2   <none>           <none>
```

And a minute and a half after that:

```text
NAME         READY   STATUS   RESTARTS      AGE   IP           NODE                NOMINATED NODE   READINESS GATES
scoreboard   2/3     Error    3 (74s ago)   93s   10.244.3.3   zero2prod-worker2   <none>           <none>
```

`READY 2/3`: one of the three containers isn't running, and `RESTARTS` keeps climbing. The `IP` stays the same: step 4 shows why. `STATUS` says `Error` most of the time. Now and then it says `CrashLoopBackOff`, and for a second after each restart even `3/3 Running`. They all point at the same problem: a container keeps stopping, and Kubernetes keeps starting it again. `STATUS` is only kubectl's summary of the latest recorded state, so watch `RESTARTS`: if it keeps climbing, it's a crash loop.

## 2. Find the cause

`kubectl describe` shows everything Kubernetes knows about the Pod. Here is the `api` container, and the events at the end:

```bash
kubectl describe pod scoreboard
```

```text
...
  api:
    Container ID:   containerd://6824a010e7cdfb332abdf5de87ca3c7af487fbf6943aefc84df466c4aa2caac7
    Image:          ghcr.io/vsindevops/scoreboard-api:1.0.0
    Image ID:       ghcr.io/vsindevops/scoreboard-api@sha256:97dd264e05dd4a6dfeb1de5fc92c09b0f0952dd4bee415f15e2ad0a0d7b85d89
    Port:           <none>
    Host Port:      <none>
    State:          Terminated
      Reason:       Error
      Exit Code:    1
      Started:      Mon, 21 Dec 2026 14:13:13 +0530
      Finished:     Mon, 21 Dec 2026 14:13:14 +0530
    Last State:     Terminated
      Reason:       Error
      Exit Code:    1
      Started:      Mon, 21 Dec 2026 14:12:44 +0530
      Finished:     Mon, 21 Dec 2026 14:12:45 +0530
    Ready:          False
    Restart Count:  3
...
Events:
  Type     Reason     Age                From               Message
  ----     ------     ----               ----               -------
  Normal   Scheduled  94s                default-scheduler  Successfully assigned default/scoreboard to zero2prod-worker2
  Normal   Pulled     94s                kubelet            spec.containers{web}: Container image "ghcr.io/vsindevops/scoreboard-web:1.0.0" already present on machine and can be accessed by the pod
  Normal   Created    94s                kubelet            spec.containers{web}: Container created
  Normal   Started    94s                kubelet            spec.containers{web}: Container started
  Normal   Pulled     94s                kubelet            spec.containers{db}: Container image "postgres:18.7-alpine" already present on machine and can be accessed by the pod
  Normal   Created    94s                kubelet            spec.containers{db}: Container created
  Normal   Started    94s                kubelet            spec.containers{db}: Container started
  Normal   Pulled     47s (x4 over 94s)  kubelet            spec.containers{api}: Container image "ghcr.io/vsindevops/scoreboard-api:1.0.0" already present on machine and can be accessed by the pod
  Normal   Created    47s (x4 over 94s)  kubelet            spec.containers{api}: Container created
  Normal   Started    47s (x4 over 94s)  kubelet            spec.containers{api}: Container started
  Warning  BackOff    46s (x3 over 91s)  kubelet            spec.containers{api}: Back-off restarting failed container api in pod scoreboard_default(d485106e-4685-49bf-a9e1-ccfd81cf4016)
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
2026-12-21T08:44:01Z INFO    scoreboard-api 1.0.0 starting (host scoreboard, port 8080)
2026-12-21T08:44:01Z ERROR   cannot listen on port 8080: [Errno 98] Address already in use
```

There it is: `api` wants port 8080, and something already has it.

What about `--previous`, the usual advice for a crashing container? It shows the run before the current one:

```bash
kubectl logs scoreboard -c api --previous
```

```text
unable to retrieve container logs for containerd://6824a010e7cdfb332abdf5de87ca3c7af487fbf6943aefc84df466c4aa2caac7
```

In this run, it asked for the container `describe` showed a moment ago. Check the Pod again:

```bash
kubectl get pod scoreboard -o wide
```

```text
NAME         READY   STATUS   RESTARTS      AGE   IP           NODE                NOMINATED NODE   READINESS GATES
scoreboard   2/3     Error    4 (49s ago)   97s   10.244.3.3   zero2prod-worker2   <none>           <none>
```

One more restart than `describe` counted: while you read `describe`, `api` crashed again, so describe's run became the run before. Kubernetes keeps only the most recent stopped copy of each container. While `STATUS` says `Error`, that copy is the run `-c api` just showed you, and the run before it is already gone. `--previous` works again once `STATUS` shows `CrashLoopBackOff` or `Running`.

Source: [kubelet reference: `--maximum-dead-containers-per-container`, default 1](https://v1-37.docs.kubernetes.io/docs/reference/command-line-tools-reference/kubelet/)

### Why

A Pod has one network, and every container in it shares that network's IP address and ports. That's why `web` could reach the API on `localhost` in lesson 1. It also means two containers in a Pod can't listen on the same port.

`web` (nginx) starts first and takes 8080. Now `api` wants 8080 too, so it can't listen, and it exits. Kubernetes restarts it, and it exits again. Each time, Kubernetes waits longer before the next try. The docs say the first restart comes at once; after that, the wait starts at 10 seconds and doubles, up to 5 minutes. Measured on this lab: 1 second, then 13, 21, 60, 89 and 161 seconds. Never shorter than the docs, sometimes longer.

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
scoreboard   3/3     Running   0          20s   10.244.1.2   zero2prod-worker   <none>           <none>
```

Compare it with the broken Pod in step 1: a different `IP`, and here even a different `NODE`. Same name, but a new Pod.

```bash
kubectl describe pod scoreboard
```

```text
...
Containers:
  web:
    Container ID:   containerd://1355076d2818155d3201a23d6f1122a975e05abe77ecef7c291985b85e54b0cf
    Image:          ghcr.io/vsindevops/scoreboard-web:1.0.0
    Image ID:       ghcr.io/vsindevops/scoreboard-web@sha256:9863c0064d9b04764d5908b16bbda3d2236cf4942a89ff84a0237d4179864d36
    Port:           8080/TCP
...
  api:
    Container ID:   containerd://94f29e66bc979ebf08b7e34863f4e704bbf6edaf5b55f925849ac78cfa99ee33
    Image:          ghcr.io/vsindevops/scoreboard-api:1.0.0
    Image ID:       ghcr.io/vsindevops/scoreboard-api@sha256:97dd264e05dd4a6dfeb1de5fc92c09b0f0952dd4bee415f15e2ad0a0d7b85d89
    Port:           8000/TCP
...
  db:
    Container ID:   containerd://fbe3a341d62a50155bbfabbb4069c62aeaf5f2d04ced0c0d76d130978c5890fc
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
POD ID              CREATED             STATE               NAME                NAMESPACE           ATTEMPT             RUNTIME
0a20cd17a0cdf       22 seconds ago      Ready               scoreboard          default             0                   (default)
815adb816d982       2 minutes ago       Ready               kube-proxy-k55m8    kube-system         0                   (default)
ece8b7ecb26be       2 minutes ago       Ready               kindnet-nb7zp       kube-system         0                   (default)
```

Three sandboxes: your Pod, and `kube-proxy` and `kindnet`, two Pods the cluster runs for itself on every node. If your new Pod landed on the same node as the broken one, you'll also see a `NotReady` `scoreboard` sandbox. That one belonged to the Pod you deleted at the start of step 3: its containers are gone, and the node clears it away later. Now the containers:

```bash
docker exec $NODE crictl ps
```

```text
CONTAINER           IMAGE               CREATED             STATE               NAME                ATTEMPT             POD ID              POD                 NAMESPACE
fbe3a341d62a5       cb8dc84633e5a       4 seconds ago       Running             db                  0                   0a20cd17a0cdf       scoreboard          default
94f29e66bc979       9e564b1dc3647       13 seconds ago      Running             api                 0                   0a20cd17a0cdf       scoreboard          default
1355076d28181       07b026a23c4a1       18 seconds ago      Running             web                 0                   0a20cd17a0cdf       scoreboard          default
10bc8b0953b62       8e13ccc0aaa68       2 minutes ago       Running             kindnet-cni         0                   ece8b7ecb26be       kindnet-nb7zp       kube-system
8e458e6be07f6       550b682d81d41       2 minutes ago       Running             kube-proxy          0                   815adb816d982       kube-proxy-k55m8    kube-system
```

`web`, `api` and `db` share one `POD ID`: they all live in the same sandbox. Each sandbox also runs one tiny process, `pause`:

```bash
docker exec $NODE pgrep -a pause
```

```text
351 /pause
358 /pause
715 /pause
```

One `pause` for each `Ready` sandbox: yours, `kube-proxy`'s and `kindnet`'s. `crictl ps` doesn't list them. `pause` holds the Pod's network open, and the Pod's containers join it. That is what a Pod really is: a shared network, with containers inside. If a container crashes and restarts, as `api` did, the network stays: that's why the Pod's IP didn't change in step 1.

Sources: [Windows containers in Kubernetes: pause container](https://v1-37.docs.kubernetes.io/docs/concepts/windows/intro/#pause-container) (it covers Linux too), [Debugging Kubernetes nodes with crictl](https://v1-37.docs.kubernetes.io/docs/tasks/debug/debug-cluster/crictl/)

## 5. The same crash in plain Docker

Docker can share a network too. `--network container:<name>` starts a container inside another container's network. (The video shows this step in chapter 6, while the broken Pod is still crashing. It doesn't touch the cluster, so you can run it at any point.)

Start `web` on its own, then start the API inside `web`'s network, on port 8080:

```bash
docker run -d --name l2-web -e API_URL=http://localhost:8000 ghcr.io/vsindevops/scoreboard-web:1.0.0
docker run --rm --network container:l2-web -e PORT=8080 ghcr.io/vsindevops/scoreboard-api:1.0.0
echo $?
```

```text
11b8749633216a611df9785d510ca48561206ece98070795b1058735df334f1d
```

```text
2026-12-21T08:44:35Z INFO    scoreboard-api 1.0.0 starting (host 11b874963321, port 8080)
2026-12-21T08:44:35Z ERROR   cannot listen on port 8080: [Errno 98] Address already in use
...
```

```text
1
```

The same error, and exit code 1, with no Kubernetes involved. (The first line is `web`'s container ID, and the API took it as its host name. Docker Desktop then adds a `What's next` tip, left out here.) On its own network, a Docker container gets its own IP address, so the API could have port 8080 there. Here it shares `web`'s.

That is a Pod's network, with one difference. In a Pod, none of your containers holds the network: `pause` does (step 4). So any of your containers can crash and restart, and the network stays.

Clean up:

```bash
docker rm -f l2-web
```

```text
l2-web
```

Sources: [Docker: container networks](https://docs.docker.com/engine/network/#container-networks), [Docker: IP addresses](https://docs.docker.com/engine/network/#ip-address-and-hostname)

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
