FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake git ca-certificates \
    libhdf5-dev libvtk9-dev libboost-all-dev libcgal-dev libtinyxml-dev \
    python3 python3-pip python3-dev python3-numpy python3-matplotlib python3-h5py cython3 python3-setuptools python3-venv \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --recursive --depth 1 https://github.com/thliebig/openEMS-Project.git /src/openEMS-Project
WORKDIR /src/openEMS-Project
RUN ./update_openEMS.sh /opt/openEMS --python --disable-GUI || (cat build_*.log 2>/dev/null | tail -50; exit 1)
ENV PATH=/opt/openEMS/bin:$PATH LD_LIBRARY_PATH=/opt/openEMS/lib
WORKDIR /work
