---
title: Home
hide:
  - navigation
  - toc
---

<div class="hero" markdown>

<h1 class="hero-logo">
  <img alt="mcDonald UAP Toolkit" src="logo-light.svg#only-light" width="460">
  <img alt="mcDonald UAP Toolkit" src="logo-dark.svg#only-dark" width="460">
</h1>

**mcDonald** is a frame-by-frame analysis toolkit for measuring the kinematics of an unknown object in a
single-camera video.

[Install](#install){ .md-button .md-button--primary }
[Try an exercise](exercises/README.md){ .md-button }
[Read the papers](publications.md){ .md-button }

</div>

mcDonald is a deterministic and multi-platform open source tool to drive scientific investigation of Unidentified Anomalous Phenomena. The toolkit works on any video, optical or infrared, including the PURSUE sensor videos or any of your own. The **mcDonald UAP Toolkit** is part of [Project Janus](https://janus.bluemarblespace.org/) by [Blue Marble Space](https://www.bluemarblespace.org/).

<div class="grid cards" markdown>

-   :material-application-outline:{ .lg } **Graphical Interface**

    ---

    Intended for people. mcDonald walks you through each step. Click the icon to launch or type:

    ```bash
    mcdonald-gui
    ```

    [![The mcDonald window on PURSUE video PR149: the ship, the object's track, and the report's headline, Subsonic motion](assets/screenshot-gui.png)](assets/screenshot-gui.png)

-   :material-console:{ .lg } **Command Line**

    ---

    Intended for developers, advanced users and AI agents. Type commands in a shell prompt.

    ```bash
    mcdonald
    ```

    [![The command line: mcdonald, and the list of its commands](assets/screenshot-cli.png)](assets/screenshot-cli.png)

</div>

## What it does, in 82 seconds

This short video shows what mcDonald does today, in version 0.6. With one button it finds a moving object, follows it, and measures it. It steps through a video frame by frame, uses a ship in the picture as a ruler, and listens to the sound track. It hides what must be hidden in a video and changes nothing else. Each release is tested on videos whose answer is already known. The video ends with what is left to build before version 1.0. It has music and no narration.

<div class="video-embed">
<iframe src="https://www.youtube-nocookie.com/embed/6siqmOQ549s" title="Measuring UAP Videos Frame by Frame: mcDonald's Road to Version 1.0" loading="lazy" allow="accelerometer; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe>
</div>

[Watch it on YouTube](https://www.youtube.com/watch?v=6siqmOQ549s).

## 33 objects that beat

In 13 PURSUE videos, 33 objects have a brightness that beats 2.3 to 11.8 times a second, each at a rate of its own. They were found, and their beats measured, with mcDonald. All 33 are in the music video for "Cygnus" by Dolphin Space Program, Jacob Haqq Misra's band. The song keeps a steady 2.13 beats a second, and the footage is shown as released, at its real speed. A [paper under review](publications.md) tests whether these beats are wingbeats.

<div class="video-embed">
<iframe src="https://www.youtube-nocookie.com/embed/VI6sTgG8Kps" title="&quot;Cygnus&quot; by Dolphin Space Program: 33 objects in PURSUE videos and their beats" loading="lazy" allow="accelerometer; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe>
</div>

[Watch it on YouTube](https://www.youtube.com/watch?v=VI6sTgG8Kps), sound on.

## Install

<!-- README: Install -->

## Mailing list

Get occasional news about mcDonald by email: new releases, new papers, and ways to support the toolkit. The form opens on Zeffy, which also handles our donations. You can unsubscribe at any time.

[Join the mailing list](https://www.zeffy.com/en-US/newsletter-form/mcdonald-uap-toolkit-mailing-list){ .md-button }
