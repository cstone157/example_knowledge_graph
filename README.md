# example_knowledge_graph

- <code>export GIT_SYNC_REPO="https://github.com/cstone157/dag_repository.git"
export GIT_SYNC_BRANCH="main"
docker compose up -d --build</code>


- Delete all existing volumes: <code>docker volume rm $(docker volume ls -q)</code>
- Delete all existing images: <code>docker rmi -f $(docker images -aq)</code>