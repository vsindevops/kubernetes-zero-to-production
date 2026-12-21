# Kubernetes Zero to Production

One app, 27 lessons, every failure explained. These are the labs for the **Kubernetes Zero to Production** series on the [Systems and Signals](https://www.youtube.com/@systemsandsignals) YouTube channel.

Every lesson takes the same app one step further: **Scoreboard**, a live cricket scoreboard with a web page, an API and a database. Each lesson opens on a real failure, shows how to find the cause, and fixes it. Each one ends on the problem the next lesson solves.

You only need to know Docker to start.

## What you need

- Docker: Docker Desktop on Mac or Windows, or Docker Engine on Linux
- [kind](https://kind.sigs.k8s.io/docs/user/quick-start/#installation), which runs a Kubernetes cluster inside Docker
- [kubectl](https://kubernetes.io/docs/tasks/tools/), the command line for Kubernetes

## Start

```bash
git clone https://github.com/vsindevops/kubernetes-zero-to-production.git
cd kubernetes-zero-to-production
kind create cluster --config setup/cluster.yaml
```

Then open [lesson 1](lesson-01-why-kubernetes-exists). [`setup/`](setup) explains the cluster.

## How a lesson works

Every lesson folder has the same four parts:

| Part | What it holds |
|---|---|
| `README.md` | The goal, every step, and the output to expect |
| `start/` | The app as it stood at the end of the lesson before. You can join at any lesson. |
| `broken/` | The change that breaks it. Apply it, then find out why. |
| `solution/` | The fix. It becomes the next lesson's `start/`. |

## Lessons

| # | Lesson | It opens on |
|---|---|---|
| 1 | [Why Kubernetes exists, and your first cluster](lesson-01-why-kubernetes-exists) | Kubernetes refuses the Compose file: `apiVersion not set, kind not set` |
| 2 | [What a Pod really is](lesson-02-what-a-pod-really-is) | One container keeps failing: `2/3` ready, and the restarts climb |
| 3 | [Deployment](lesson-03-deployment) | Delete the pod, and nothing brings it back |

A new lesson every Saturday.

## The app

[`app/`](app) has the source of both images, a Compose file to run the app on plain Docker, and what every endpoint and setting is for. The images are public, so you never need to log in to a registry:

- `ghcr.io/vsindevops/scoreboard-web`
- `ghcr.io/vsindevops/scoreboard-api`

Both are built for Intel/AMD (`amd64`) and Apple silicon or ARM (`arm64`).

## Stay safe

- The labs create one kind cluster, `zero2prod`, and in lesson 1 one Docker Compose project, `scoreboard`. Your other clusters and containers are never touched.
- To delete everything the labs made: `kind delete cluster --name zero2prod`
- The password in the lesson files, `change-me`, is for the lab only. Lesson 8 moves it into a Secret.

## License

[MIT](LICENSE)
