# 官网落地页: 纯静态文件 + nginx。没有构建步骤, 改完 public/ 重新 build 即生效。
#
# 基础镜像与 admin/Dockerfile 用同一个 nginx:1 —— 生产服务器拉不动 Docker Hub,
# 复用已在服务器本地的镜像, 避免部署时因拉取新基础镜像而失败。
FROM nginx:1

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY public /usr/share/nginx/html

EXPOSE 80
