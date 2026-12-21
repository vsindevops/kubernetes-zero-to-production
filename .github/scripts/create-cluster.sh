#!/usr/bin/env bash
# For CI: install kind and create the lab cluster from setup/cluster.yaml.
#   pinned  kind v0.33.0 and the node image pinned in setup/cluster.yaml
#   newest  kind's latest release and the newest node image it lists
# On your own computer, use the README's steps instead: this script installs
# kind into /usr/local/bin with sudo.
set -euo pipefail
cd "$(dirname "$0")/../.."
mode=${1:-pinned}

# GitHub's API limits calls without a token; in CI the workflow passes one.
api() { curl -fsSL ${GITHUB_TOKEN:+-H "Authorization: Bearer $GITHUB_TOKEN"} "https://api.github.com/repos/kubernetes-sigs/kind/$1"; }

if [ "$mode" = newest ]; then
  version=$(api releases/latest | jq -r .tag_name)
else
  version=v0.33.0
fi
os=$(uname -s | tr '[:upper:]' '[:lower:]')
arch=$(uname -m | sed 's/x86_64/amd64/; s/aarch64/arm64/')
curl -fsSLo kind "https://kind.sigs.k8s.io/dl/$version/kind-$os-$arch"
chmod +x kind
sudo mv kind /usr/local/bin/kind
kind version

if [ "$mode" = newest ]; then
  # The first node image in kind's release notes is its newest Kubernetes.
  image=$(api "releases/tags/$version" | jq -r .body | grep -o 'kindest/node:v[0-9.]*@sha256:[0-9a-f]*' | head -1)
  echo "newest node image: $image"
  kind create cluster --config setup/cluster.yaml --image "$image"
else
  kind create cluster --config setup/cluster.yaml
fi
kubectl get nodes -o wide
