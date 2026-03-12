import torch
from pathlib import Path

from src.models.rgcn_model import RGCN
from src.data.load_biokg import load_biokg_as_hetero
from src.utils.mapping_loader import load_entity_mappings


def resolve_mapping_dir():
    candidates = [
        Path("dataset/biokg/mapping"),
        Path("dataset/biokg/ogbl_biokg/mapping"),
        Path("dataset/ogbl_biokg/mapping"),
    ]

    for candidate in candidates:
        if candidate.exists():
            return str(candidate)

    raise FileNotFoundError("Could not locate the BioKG mapping directory after dataset download.")

# Device
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

# Load heterogeneous BioKG graph
graph = load_biokg_as_hetero().to(device)

# Metadata for node/edge types
metadata = graph.metadata()
num_nodes_dict = {k: v.num_nodes for k, v in graph.node_items()}
rel_type_to_id = {rel: i for i, rel in enumerate(graph.edge_types)}

# Build flattened edge_index and edge_type for RGCN
edge_types, edge_indices = [], []
for (src, rel, dst), edge_index in graph.edge_index_dict.items():
    edge_types.append(torch.full((edge_index.size(1),), rel_type_to_id[(src, rel, dst)]))
    edge_indices.append(edge_index)

flat_edge_index = torch.cat(edge_indices, dim=1)
flat_edge_type = torch.cat(edge_types, dim=0)

# Initialize RGCN
model = RGCN(
    metadata=metadata,
    num_nodes_dict=num_nodes_dict,
    hidden_channels=64,
    out_channels=2,
    num_layers=2
).to(device)

# Load pretrained RGCN checkpoint
checkpoint = torch.load("models/model_checkpoint.pt", map_location=device)
model.load_state_dict(checkpoint["model_state_dict"])
model.eval()

# Entity name mapping
entity_mappings = load_entity_mappings(resolve_mapping_dir())

# Debug info
print(f"✅ flat_edge_index shape: {flat_edge_index.shape}")
print(f"✅ flat_edge_type shape: {flat_edge_type.shape}")
