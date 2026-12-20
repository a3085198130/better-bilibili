from typing import NotRequired, TypedDict


class Creator(TypedDict):
    mid: int
    name: str
    face: str
    sign: str
    fans: int | str | None
    following_count: NotRequired[int | None]
    likes: NotRequired[int | None]
    following: NotRequired[bool | None]
    archives: NotRequired[int | None]
    from_video: NotRequired[bool]
    warning: NotRequired[str]


class Video(TypedDict):
    bvid: str
    title: str
    pic: str
    created: int
    duration: str | int | None
    play: int | str
