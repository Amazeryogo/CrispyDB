docker build /home/suvid/Projects/CrispyDB -tag crispydb:latest
docker run -e CRISPY_TOKEN --publish 5000:5000 crispydb:latest
