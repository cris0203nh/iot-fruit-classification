from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import onnxruntime as ort



# Contour helpers from Ultralytics 8.4.205
# Original license: AGPL-3.0

def min_index(arr1: np.ndarray, arr2: np.ndarray):
    """Find a pair of indexes with the shortest distance between two arrays of 2D points.

    Args:
        arr1 (np.ndarray): A NumPy array of shape (N, 2) representing N 2D points.
        arr2 (np.ndarray): A NumPy array of shape (M, 2) representing M 2D points.

    Returns:
        (tuple[int, int]): A tuple (idx1, idx2) where idx1 is the index in arr1 and idx2 is the index in arr2 of the
            pair with the shortest distance.
    """
    dis = ((arr1[:, None, :] - arr2[None, :, :]) ** 2).sum(-1)
    return np.unravel_index(np.argmin(dis, axis=None), dis.shape)


def merge_multi_segment(segments: list[list]):
    """Merge multiple segments into one by connecting them at their closest points.

    This function connects the coordinates with the minimum distance between each segment with a thin line to merge all
    segments into one.

    Args:
        segments (list[list]): Original segmentations in COCO's JSON file. Each element is a list of coordinates, like
            [segmentation1, segmentation2,...].

    Returns:
        (list[np.ndarray]): A list of connected segments represented as NumPy arrays.
    """
    s = []
    segments = [np.array(i).reshape(-1, 2) for i in segments]
    idx_list = [[] for _ in range(len(segments))]

    # Record the indexes with min distance between each segment
    for i in range(1, len(segments)):
        idx1, idx2 = min_index(segments[i - 1], segments[i])
        idx_list[i - 1].append(idx1)
        idx_list[i].append(idx2)

    # Use two round to connect all the segments
    for k in range(2):
        # Forward connection
        if k == 0:
            for i, idx in enumerate(idx_list):
                # Middle segments have two indexes, reverse the segment and map its indexes into the reversed order
                if len(idx) == 2 and idx[0] > idx[1]:
                    idx = [len(segments[i]) - 1 - x for x in idx]
                    segments[i] = segments[i][::-1, :]

                segments[i] = np.roll(segments[i], -idx[0], axis=0)
                segments[i] = np.concatenate([segments[i], segments[i][:1]])
                # Deal with the first segment and the last one
                if i in {0, len(idx_list) - 1}:
                    s.append(segments[i])
                else:
                    idx = [0, idx[1] - idx[0]]
                    s.append(segments[i][idx[0] : idx[1] + 1])

        else:
            for i in range(len(idx_list) - 1, -1, -1):
                if i not in {0, len(idx_list) - 1}:
                    idx = idx_list[i]
                    nidx = abs(idx[1] - idx[0])
                    s.append(segments[i][nidx:])
    return s


class AgroScanONNX:
    names = {0: "mango fruit", 1: "tomato fruit"}

    def __init__(self, model_path):
        path = Path(model_path)

        if not path.is_file():
            raise RuntimeError("Modelo ONNX no encontrado")

        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1

        self.session = ort.InferenceSession(
            str(path),
            sess_options=options,
            providers=["CPUExecutionProvider"]
        )

        self.input_name = self.session.get_inputs()[0].name

    @staticmethod
    def nms(boxes, scores, classes, iou, max_det):
        order = np.argsort(-scores, kind="stable")
        keep = []

        while len(order) and len(keep) < max_det:
            i = order[0]
            keep.append(i)
            rest = order[1:]

            if not len(rest):
                break

            x1 = np.maximum(boxes[i, 0], boxes[rest, 0])
            y1 = np.maximum(boxes[i, 1], boxes[rest, 1])
            x2 = np.minimum(boxes[i, 2], boxes[rest, 2])
            y2 = np.minimum(boxes[i, 3], boxes[rest, 3])

            intersection = (
                np.maximum(0, x2 - x1)
                * np.maximum(0, y2 - y1)
            )

            area_i = (
                max(0, boxes[i, 2] - boxes[i, 0])
                * max(0, boxes[i, 3] - boxes[i, 1])
            )

            area_rest = (
                np.maximum(0, boxes[rest, 2] - boxes[rest, 0])
                * np.maximum(0, boxes[rest, 3] - boxes[rest, 1])
            )

            union = area_i + area_rest - intersection

            overlap = intersection / np.maximum(union, 1e-9)

            order = rest[
                (overlap <= iou)
                | (classes[rest] != classes[i])
            ]

        return np.asarray(keep, dtype=np.int64)

    def predict(
        self, source, imgsz=512, conf=0.25,
        iou=0.50, max_det=10, device="cpu",
        verbose=False, **kwargs
    ):
        if imgsz != 512:
            raise ValueError("El modelo requiere 512 x 512")

        frame = (
            cv2.imread(str(source))
            if isinstance(source, (str, Path))
            else source
        )

        if frame is None or frame.ndim != 3:
            raise ValueError("Imagen invalida")

        h, w = frame.shape[:2]
        size = 512

        gain = min(size / h, size / w)

        nw = max(round(w * gain), 1)
        nh = max(round(h * gain), 1)

        gx, gy = nw / w, nh / h

        left = round((size - nw) / 2 - 0.1)
        top = round((size - nh) / 2 - 0.1)

        resized = cv2.resize(
            frame, (nw, nh),
            interpolation=cv2.INTER_LINEAR
        )

        padded = cv2.copyMakeBorder(
            resized,
            top, size - nh - top,
            left, size - nw - left,
            cv2.BORDER_CONSTANT,
            value=(114, 114, 114)
        )

        tensor = np.ascontiguousarray(
            padded[:, :, ::-1].transpose(2, 0, 1)[None],
            dtype=np.float32
        ) / np.float32(255.0)

        pred, proto = self.session.run(
            None, {self.input_name: tensor}
        )

        rows = pred[0].T

        if rows.shape[1] != 38:
            raise RuntimeError("Salida YOLOE incompatible")

        class_scores = rows[:, 4:6]

        classes = class_scores.argmax(axis=1)
        scores = class_scores.max(axis=1)

        valid = (
            np.isfinite(rows).all(axis=1)
            & (scores > conf)
        )

        rows = rows[valid]
        scores = scores[valid]
        classes = classes[valid]

        if not len(rows):
            return [SimpleNamespace(
                names=self.names,
                boxes=[],
                masks=None
            )]

        boxes = rows[:, :4].copy()

        boxes[:, 0] = rows[:, 0] - rows[:, 2] / 2
        boxes[:, 1] = rows[:, 1] - rows[:, 3] / 2
        boxes[:, 2] = rows[:, 0] + rows[:, 2] / 2
        boxes[:, 3] = rows[:, 1] + rows[:, 3] / 2

        keep = self.nms(
            boxes, scores, classes, iou, max_det
        )

        prototypes = proto[0]
        c, mh, mw = prototypes.shape

        output_boxes = []
        output_masks = []
        polygons = []

        for i in keep:
            box = boxes[i].copy()

            logits = (
                rows[i, 6:] @ prototypes.reshape(c, -1)
            ).reshape(mh, mw)

            mask = (
                cv2.resize(
                    logits, (size, size),
                    interpolation=cv2.INTER_LINEAR
                ) > 0
            ).astype(np.uint8)

            x1, y1, x2, y2 = box

            xs = np.arange(size)[None, :]
            ys = np.arange(size)[:, None]

            mask *= (
                (xs >= x1) & (xs < x2)
                & (ys >= y1) & (ys < y2)
            )

            if not mask.any():
                continue

            contours = cv2.findContours(
                mask,
                cv2.RETR_EXTERNAL,
                cv2.CHAIN_APPROX_SIMPLE
            )[0]

            if contours:
                points = (
                    np.concatenate(
                        merge_multi_segment(
                            [x.reshape(-1, 2) for x in contours]
                        )
                    )
                    if len(contours) > 1
                    else contours[0].reshape(-1, 2)
                ).astype(np.float32)

                points[:, 0] = np.clip(
                    (points[:, 0] - left) / gx, 0, w
                )

                points[:, 1] = np.clip(
                    (points[:, 1] - top) / gy, 0, h
                )
            else:
                points = np.empty((0, 2), np.float32)

            box[[0, 2]] = np.clip(
                (box[[0, 2]] - left) / gx, 0, w
            )

            box[[1, 3]] = np.clip(
                (box[[1, 3]] - top) / gy, 0, h
            )

            output_boxes.append(SimpleNamespace(
                cls=np.array([classes[i]]),
                conf=np.array([scores[i]]),
                xyxy=box.reshape(1, 4)
            ))

            polygons.append(points)
            output_masks.append(mask)

        return [SimpleNamespace(
            names=self.names,
            boxes=output_boxes,
            masks=SimpleNamespace(
                xy=polygons,
                data=np.asarray(output_masks)
            ) if output_masks else None
        )]
