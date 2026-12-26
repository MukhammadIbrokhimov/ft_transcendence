#!/usr/bin/env bash
set -euo pipefail

pull_image() {
    local image=$1 mirror="public.ecr.aws/docker/library/$1"

    if docker pull "$image"; then
        return 0
    fi

    printf 'Trying the ECR Public mirror for %s.\n' "$image"
    docker pull "$mirror" && docker tag "$mirror" "$image"
}

# Use the versioned images from Compose so startup can reuse the pulled tags.
images=$(docker compose config --images "$@")
while IFS= read -r image; do
    if ! pull_image "$image"; then
        printf 'Both registries failed for %s. Retrying the image pull.\n' "$image" >&2
        sleep 5
        pull_image "$image"
    fi
done <<< "$images"
