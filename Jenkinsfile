pipeline {
  agent any
  options { disableConcurrentBuilds(); timestamps(); skipDefaultCheckout() }
  triggers {
    githubPush()
    pollSCM('H/5 * * * *')
  }
  parameters { booleanParam(name: 'DEPLOY_UI', defaultValue: false, description: 'Deploy the optional LibreChat UI overlay') }
  environment {
    IMAGE_REPOSITORY = credentials('spe-dockerhub-repository')
  }
  stages {
    stage('Checkout') { steps { checkout scm; script { env.IMAGE_TAG = sh(returnStdout: true, script: 'git rev-parse --short=12 HEAD').trim() } } }
    stage('Test') { steps { sh 'python3 -m venv .venv-ci && .venv-ci/bin/pip install -r agentic-learning-platform/backend/requirements-dev.txt && cd agentic-learning-platform && PYTHONPATH=backend ../.venv-ci/bin/python -m pytest -q && cd .. && .venv-ci/bin/python -m pytest -q devops/tests' } }
    stage('Validate deployment') { steps { sh 'LEARNER_ACCOUNTS_FILE=/dev/null docker compose -f devops/compose.yaml config --quiet && kubectl kustomize devops/k8s/base >/dev/null && kubectl kustomize devops/k8s/ui >/dev/null && kubectl kustomize devops/k8s/docker/ui >/dev/null && ansible-playbook -i devops/ansible/inventory.ini devops/ansible/site.yml --syntax-check' } }
    stage('Build') { steps { sh 'docker build -f devops/docker/app.Dockerfile -t "$IMAGE_REPOSITORY:$IMAGE_TAG" .' } }
    stage('Test image') { steps { sh '''docker run --rm --entrypoint /bin/sh -v "$PWD/agentic-learning-platform:/source:ro" -w /source "$IMAGE_REPOSITORY:$IMAGE_TAG" -c 'pip install --quiet --user pytest && PYTHONPATH=/app:/source python -m pytest -q -p no:cacheprovider tests' ''' } }
    stage('Push') { steps { withCredentials([usernamePassword(credentialsId: 'spe-dockerhub', usernameVariable: 'REGISTRY_USER', passwordVariable: 'REGISTRY_PASSWORD')]) { sh '''set +x
if [ -n "${DOCKER_CONTEXT:-}" ] || [ -z "${DOCKER_HOST:-}" ]; then
  DOCKER_HOST="$(docker context inspect "$(docker context show)" --format '{{.Endpoints.docker.Host}}')"
fi
export DOCKER_HOST
unset DOCKER_CONTEXT
export DOCKER_CONFIG="$(mktemp -d)"
trap 'rm -rf -- "$DOCKER_CONFIG"' EXIT
printf %s "$REGISTRY_PASSWORD" | docker login --username "$REGISTRY_USER" --password-stdin
docker push "$IMAGE_REPOSITORY:$IMAGE_TAG"''' } } }
    stage('Deploy') { steps { withCredentials([file(credentialsId: 'spe-kubeconfig', variable: 'KUBECONFIG')]) { sh 'if [ "$DEPLOY_UI" = true ]; then overlay=ui; else overlay=base; fi; ansible-playbook -i devops/ansible/inventory.ini devops/ansible/site.yml -e "app_image=$IMAGE_REPOSITORY:$IMAGE_TAG deployment_overlay=$overlay deployment_container_runtime=${SPE_CONTAINER_LOG_RUNTIME:-cri}"' } } }
  }
  post {
    always {
      script {
        if (env.NOTIFICATION_EMAIL?.trim()) {
          try {
            mail to: env.NOTIFICATION_EMAIL.trim(),
              subject: "Jenkins ${currentBuild.currentResult}: ${env.JOB_NAME} #${env.BUILD_NUMBER}",
              body: """Build: ${env.JOB_NAME} #${env.BUILD_NUMBER}
Result: ${currentBuild.currentResult}
Build URL: ${env.BUILD_URL}
"""
          } catch (Exception error) {
            echo "Email notification could not be sent: ${error.message}"
          }
        } else {
          echo 'Email notification skipped because NOTIFICATION_EMAIL is not configured.'
        }
      }
    }
  }
}
