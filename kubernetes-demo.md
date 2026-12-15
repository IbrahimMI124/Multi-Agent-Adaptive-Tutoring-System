# Kubernetes demonstration

Run these commands from the project root with Docker Desktop and the
`kind-spe-devops` Kubernetes cluster running. The script uses the
`spe-devops` namespace by default.

## Check the current state

```bash
python3 k8s-demo.py status --context kind-spe-devops
```

The learner API is configured for one replica. The gateway uses a rolling
deployment and an HPA with a minimum of two and a maximum of five replicas.
The output includes the deployed learner image, gateway CPU usage, and the
HPA scale-down stabilization window.

## Demonstrate replica recovery

```bash
python3 k8s-demo.py replica --context kind-spe-devops
```

The script deletes the learner API pod and watches Kubernetes create a
replacement. It reports success when the replacement is ready and the
deployment has one ready replica. The learner API can be briefly unavailable
while its single pod is replaced.

## Watch a Jenkins deployment

Start the watch before starting the Jenkins build:

```bash
python3 k8s-demo.py rollout --context kind-spe-devops
```

The script shows the learner image, deployment generation, and ready and
available replicas. It reports success after a changed deployment becomes
ready. A build of the same commit can leave the image and deployment
unchanged. Use the Jenkins build console to show the trigger, build stages,
and deployment result.

If you know the expected image tag, add it to the command:

```bash
python3 k8s-demo.py rollout --context kind-spe-devops --expected-tag YOUR_COMMIT_TAG
```

## Demonstrate autoscaling

```bash
python3 k8s-demo.py hpa --context kind-spe-devops
```

The script starts a temporary pod that sends requests to the gateway. It
prints gateway CPU usage and replica counts, stops the load after observing
scale-up, then waits for scale-down. It removes the load pod on completion
or interruption.

The local demo sets a 60-second scale-down stabilization window. Metrics
sampling and pod termination can make the total wait longer. The HPA scales
the gateway; the learner API remains configured for one replica.

The 60-second setting is in `devops/k8s/base/gateway.yaml`. Commit and push
that manifest change before using a Jenkins deployment to preserve the setting
in future rollouts.
