# Web Application Deployment - WUDA Project

## Overview

The aim of this project was to prepare a basic Django web application for an automated deployment process to a production environment.

The project includes adapting the application to run in Docker containers, configuring a CI/CD pipeline using GitHub Actions, building and publishing container images, and later deploying the application to a Kubernetes cluster using Helm Charts.

Additionally, monitoring of the production application and alerting mechanisms will be implemented.

![C4 Container Diagram](./docs/c4-container-diagram.png)
**Figure 1. C4 Container Diagram of the System**

## Stage 1 - Dockerization and CI/CD

The first stage focused on preparing the Django application for production and automating the process of building and publishing Docker images.

The following tasks were completed:

- Replaced the local SQLite database used by the application with a production MySQL database.
- Disabled development tools and configurations in the application.
- Configured Gunicorn as the production application server.
- Created a `Dockerfile` for building the web application image.
- Created a `docker-compose.yml` file to manage the execution of the database and web application containers.
- Created a CI/CD workflow using GitHub Actions, triggered by repository updates. The workflow:
  - Checks the application code.
  - Runs automated tests.
  - Builds the web application Docker image.
  - Publishes the image to GitHub Container Registry (GHCR).

![CI/CD Pipeline Diagram](./docs/cicd-pipeline.png)
**Figure 2. CI/CD Pipeline Diagram**

## Stage 2 - Kubernetes Deployment

The second stage revolved around deploying the system to a Kubernetes cluster using Helm. It was also required to provide ability to modify cluster elements using values.yaml file.

The following tasks were completed:
- Installed K3s on a Linux-based VM.
- Designed cluster architecture and displayed it on a diagram.
- Created a Kubernetes namespace for the application.
- Created Helm Chart templates for the individual application components and Kubernetes resources.
- Deployed the application to the Kubernetes cluster using Helm.
- Verified the deployment and tested the ability to scale the application by modifying the number of replicas through the Helm values file.

![Cluster Architecture Diagram](./docs/cluster-architecture.png)
**Figure 3. Cluster Architecture Diagram**